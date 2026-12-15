"""Exercise the shared IAM client against the service's ASGI app and PostgreSQL."""

import secrets

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from testcontainers.community.postgres import PostgresContainer

from dq_http import IamClient, IamError
from iam.auth import bootstrap
from iam.database import migrate
from iam.main import create_app


def test_shared_client_session(monkeypatch):
    with PostgresContainer(
        "postgres:19.0", dbname="dq_iam", password=secrets.token_hex(24), driver=None
    ) as database:
        monkeypatch.setenv("IAM_DATABASE_URL", database.get_connection_url())
        migrate()
        password = secrets.token_urlsafe(24)
        bootstrap("first", SecretStr(password))
        with TestClient(create_app(), client=("127.0.0.1", 12345)) as transport:
            iam = IamClient(transport)
            token = iam.login("first", password)
            iam.logout(token)
            with pytest.raises(IamError) as revoked:
                iam.logout(token)
            assert (revoked.value.status_code, revoked.value.code) == (401, "invalid_session")
