"""Drive the Streamlit widgets through the same HTTP client as the running UI."""

import json
from pathlib import Path

import httpx
import pytest
import respx
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "src/ui/main.py"
IAM = "http://iam.test:8000"
LOGIN = f"{IAM}/api/v1/auth/login"
LOGOUT = f"{IAM}/api/v1/auth/logout"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("IAM_URL", IAM)
    return AppTest.from_file(str(APP)).run()


def submit(app, username="alice", password="example-pass"):
    app.text_input(key="username").input(username)
    app.text_input(key="password").input(password)
    app.button[0].click().run()
    assert not app.exception


def bearer(token):
    return httpx.Response(200, json={"access_token": token, "token_type": "bearer"})


def test_separate_sessions_and_reruns(app):
    other = AppTest.from_file(str(APP)).run()
    with respx.mock() as iam:
        login = iam.post(LOGIN).mock(side_effect=[bearer("first-token"), bearer("second-token")])
        logout = iam.post(LOGOUT).mock(return_value=httpx.Response(204))

        submit(app)
        assert json.loads(login.calls.last.request.content) == {
            "username": "alice",
            "password": "example-pass",
        }
        assert app.session_state["password"] == ""
        assert app.session_state["access_token"] == "first-token"
        assert not app.text_input
        assert other.button[0].label == "Войти"
        assert "access_token" not in other.session_state

        submit(other, "bob", "another-pass")
        app.run()
        other.run()
        assert login.call_count == 2
        assert other.session_state["access_token"] == "second-token"

        assert app.button[0].label == "Выйти"
        app.button[0].click().run()
        assert logout.calls.last.request.headers["Authorization"] == "Bearer first-token"
        assert "access_token" not in app.session_state
        assert app.button[0].label == "Войти"
        assert not app.error
        app.run()
        other.run()
        assert logout.call_count == 1
        assert login.call_count == 2
        assert other.session_state["access_token"] == "second-token"


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "Неверный логин или пароль"),
        (403, "Доступ к системе запрещён"),
        (422, "Проверьте логин и пароль"),
        (429, "Слишком много попыток"),
        (500, "Не удалось выполнить вход"),
        (503, "временно недоступен"),
        (200, "Не удалось выполнить вход"),  # Invalid successful response.
    ],
)
def test_rejected_login_clears_password(app, status, message):
    response = httpx.Response(
        status,
        json={
            "code": "iam_error",
            "message": "untrusted diagnostic",
            "request_id": "id",
            "details": {},
        },
    )
    with respx.mock() as iam:
        login = iam.post(LOGIN).mock(return_value=response)
        submit(app)
        assert message in app.error[0].value
        assert "untrusted diagnostic" not in app.error[0].value
        assert app.text_input(key="password").value == ""
        assert app.session_state["password"] == ""
        assert "access_token" not in app.session_state
        app.run()
        assert login.call_count == 1


def test_empty_username_clears_password_without_request(app):
    with respx.mock() as iam:
        submit(app, username="  ")
        assert "Введите логин и пароль" in app.error[0].value
        assert app.session_state["password"] == ""
        assert not iam.calls


def test_unreachable_iam_requires_explicit_retry(app):
    with respx.mock() as iam:
        login = iam.post(LOGIN).mock(side_effect=[httpx.ConnectError("unreachable"), bearer("ok")])
        submit(app)
        assert "временно недоступен" in app.error[0].value
        assert app.text_input(key="password").value == ""
        app.run()
        assert "access_token" not in app.session_state
        assert login.call_count == 1
        submit(app)
        assert app.session_state["access_token"] == "ok"


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("timeout"), httpx.Response(401)])
def test_logout_with_unconfirmed_or_expired_session(app, failure):
    with respx.mock() as iam:
        iam.post(LOGIN).mock(return_value=bearer("old-token"))
        logout = iam.post(LOGOUT).mock(side_effect=[failure])
        submit(app)
        app.button[0].click().run()
        assert not app.exception
        assert app.button[0].label == "Войти"
        assert "access_token" not in app.session_state
        if isinstance(failure, httpx.ReadTimeout):
            assert "IAM не подтвердил отзыв токена" in app.error[0].value
        else:
            assert not app.error
        app.run()
        assert logout.call_count == 1
