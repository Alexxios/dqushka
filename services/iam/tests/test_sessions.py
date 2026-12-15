"""INT-11 via FastAPI with the packaged migrations and a disposable PostgreSQL."""

import base64
import hashlib
import logging
import secrets
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from pydantic import SecretStr
from testcontainers.community.postgres import PostgresContainer

from dq_contracts import ApiError, LoginResponse
from iam import cli
from iam.auth import AlreadyInitializedError, bootstrap
from iam.database import DatabaseUnavailableError, connect, current_revision, migrate
from iam.main import create_app

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"


@pytest.fixture(scope="module")
def database_url():
    with PostgresContainer(
        "postgres:19.0",
        username="iam_test",
        dbname="dq_iam",
        password=secrets.token_hex(24),
        driver=None,
    ) as pg:
        yield pg.get_connection_url()


@pytest.fixture
def fresh_db(database_url, monkeypatch):
    # All DDL in this suite targets only this test container.
    monkeypatch.setenv("IAM_DATABASE_URL", database_url)
    yield
    with connect() as conn:
        conn.execute(
            "DROP TABLE IF EXISTS iam_login_failures, iam_sessions, iam_accounts, iam_schema_versions"
        )


@pytest.fixture
def admin(fresh_db):
    migrate()
    password = secrets.token_urlsafe(24)
    bootstrap("admin", SecretStr(password))
    return {"username": "admin", "password": password}


def client(address="127.0.0.1"):
    return TestClient(create_app(), client=(address, 12345))


def check_error(response, status, code):
    assert response.status_code == status
    error = ApiError.model_validate_json(response.content)
    assert error.code == code
    assert error.request_id == response.headers["X-Request-ID"]
    assert error.details == {}


def test_migration_then_cli_bootstrap_and_upgrade(fresh_db, monkeypatch, capsys):
    with connect() as conn:
        assert current_revision(conn) == 0
    migrate(1)
    password = secrets.token_urlsafe(24)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: password)
    monkeypatch.setattr(sys, "argv", ["dq-iam", "bootstrap-admin", "first"])
    cli.main()
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 1
    assert password not in "".join(capsys.readouterr())
    monkeypatch.setattr(sys, "argv", ["dq-iam", "migrate"])
    cli.main()
    cli.main()
    monkeypatch.setattr(sys, "argv", ["dq-iam", "version"])
    cli.main()
    assert capsys.readouterr().out.strip() == "2"
    assert client().post(LOGIN, json={"username": "first", "password": password}).status_code == 200


def test_concurrent_bootstrap_creates_only_one_admin(fresh_db):
    migrate()

    def attempt(username):
        try:
            bootstrap(username, SecretStr(secrets.token_hex(16)))
        except AlreadyInitializedError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(attempt, ("one", "two"))) == [False, True]
    with connect() as conn:
        assert conn.execute("SELECT role FROM iam_accounts").fetchall() == [("administrator",)]


def test_login_logout_storage_and_secrecy(admin, caplog):
    caplog.set_level(logging.DEBUG)
    with client() as api:
        assert api.get("/health/ready").status_code == 200
        verified = []
        for _ in range(2):
            reply = api.post(LOGIN, json=admin)
            assert reply.status_code == 200
            assert reply.headers["Cache-Control"] == "no-store"
            assert set(reply.json()) == {"access_token", "token_type"}
            session = LoginResponse.model_validate_json(reply.content)
            verified.append(session.access_token.get_secret_value())
        token, other = verified
        assert token != other
        assert len(base64.urlsafe_b64decode(token + "=")) == 32
        digest = hashlib.sha256(token.encode()).digest()
        with connect() as conn:
            [(stored_password,)] = conn.execute("SELECT password_hash FROM iam_accounts")
            assert stored_password.startswith("$argon2id$")
            assert PasswordHasher().verify(stored_password, admin["password"])
            [(stored_token, remaining, revoked)] = conn.execute(
                """SELECT token_hash, expires_at - clock_timestamp(), revoked_at FROM iam_sessions
                   WHERE token_hash = %s""",
                (digest,),
            )
            assert stored_token == digest
            assert timedelta(hours=7, minutes=59) < remaining <= timedelta(hours=8)
            assert revoked is None
        headers = {"Authorization": f"Bearer {token}"}
        reply = api.post(LOGOUT, headers=headers)
        assert reply.status_code == 204 and reply.content == b""
        check_error(api.post(LOGOUT, headers=headers), 401, "invalid_session")
        with connect() as conn:
            assert conn.execute(
                "SELECT revoked_at IS NOT NULL FROM iam_sessions WHERE token_hash = %s", (digest,)
            ).fetchone() == (True,)
            conn.execute(
                "UPDATE iam_sessions SET expires_at = clock_timestamp() WHERE revoked_at IS NULL"
            )
        check_error(
            api.post(LOGOUT, headers={"Authorization": f"Bearer {other}"}), 401, "invalid_session"
        )
        check_error(api.post(LOGOUT), 401, "invalid_session")
    for secret in (admin["password"], *verified):
        assert secret not in caplog.text


def test_parallel_failures_share_account_limit_and_expire(admin):
    def fail(n):
        with client(f"192.0.2.{n}") as api:
            return api.post(LOGIN, json={**admin, "password": "wrong"}).status_code

    with ThreadPoolExecutor(max_workers=6) as workers:
        assert sorted(workers.map(fail, range(1, 7))) == [401] * 5 + [429]
    with client() as api:
        check_error(api.post(LOGIN, json=admin), 429, "login_limited")
        with connect() as conn:
            conn.execute(
                "UPDATE iam_login_failures SET failed_at = clock_timestamp() - interval '60 seconds'"
            )
        assert api.post(LOGIN, json=admin).status_code == 200


def test_address_limit_counts_unknown_names_and_ignores_forwarded_headers(admin):
    with client() as api:
        for i in range(5):
            reply = api.post(LOGIN, json={"username": f"unknown{i}", "password": "wrong"})
            check_error(reply, 401, "invalid_credentials")
        check_error(
            api.post(LOGIN, json=admin, headers={"X-Forwarded-For": "192.0.2.1"}),
            429,
            "login_limited",
        )
    with client("192.0.2.1") as other:
        assert other.post(LOGIN, json=admin).status_code == 200


def test_unavailable_database_and_validation_are_sanitized(monkeypatch, caplog):
    monkeypatch.setenv("IAM_DATABASE_URL", "postgresql://iam@localhost/unrelated")
    with pytest.raises(DatabaseUnavailableError):
        migrate()
    with client() as api:
        assert api.get("/health/live").status_code == 200
        check_error(api.get("/health/ready"), 503, "iam_unavailable")
        marker = secrets.token_urlsafe(24)
        reply = api.post(LOGIN, json={"username": [marker], "password": marker})
        check_error(reply, 422, "invalid_request")
        assert marker not in reply.text
        check_error(
            api.post(LOGIN, json={"username": "first", "password": marker}), 503, "iam_unavailable"
        )
        assert marker not in caplog.text
        assert (
            api.get("/openapi.json")
            .json()["paths"][LOGIN]["post"]["responses"]["422"]["content"]["application/json"][
                "schema"
            ]["$ref"]
            .endswith("/ApiError")
        )


def test_bootstrap_refuses_visible_input(fresh_db, monkeypatch, capsys):
    import warnings

    migrate()

    def no_hidden_terminal(prompt):
        warnings.warn("No hidden input", cli.getpass.GetPassWarning, stacklevel=2)
        pytest.fail("getpass fell back to visible input")

    monkeypatch.setattr(cli.getpass, "getpass", no_hidden_terminal)
    monkeypatch.setattr(sys, "argv", ["dq-iam", "bootstrap-admin", "first"])
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 1
    assert "hidden input" in capsys.readouterr().err
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM iam_accounts").fetchone() == (0,)


def test_invalid_stored_password_hash_is_unavailable(admin):
    with connect() as conn:
        conn.execute("UPDATE iam_accounts SET password_hash = 'invalid'")
    with client() as api:
        check_error(api.post(LOGIN, json=admin), 503, "iam_unavailable")
