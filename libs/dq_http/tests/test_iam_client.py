import json

import httpx
import pytest

from dq_http import IamClient, IamError


def test_login_and_logout_use_the_public_iam_contract():
    paths = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        paths.append(request.url.path)
        if request.url.path.endswith("/login"):
            assert "authorization" not in request.headers
            assert json.loads(request.content) == {"username": "alice", "password": "sample"}
            return httpx.Response(200, json={"access_token": "session-a", "token_type": "bearer"})
        assert request.headers["authorization"] == "Bearer session-a"
        return httpx.Response(204)

    with httpx.Client(base_url="http://iam", transport=httpx.MockTransport(respond)) as http:
        iam = IamClient(http)
        iam.logout(iam.login("alice", "sample"))
        iam.login("alice", "sample")
    assert paths == ["/api/v1/auth/login", "/api/v1/auth/logout", "/api/v1/auth/login"]


@pytest.mark.parametrize(
    "reply,expected",
    [
        (
            httpx.Response(
                401,
                json={
                    "code": "invalid_credentials",
                    "message": "Denied",
                    "details": {},
                    "request_id": "req-2",
                },
            ),
            (401, "invalid_credentials"),
        ),
        (httpx.Response(503, text="gateway diagnostic"), (503, "iam_error")),
        (httpx.Response(200, json={"access_token": "sensitive"}), (502, "invalid_iam_response")),
        (
            httpx.Response(307, headers={"location": "https://other.invalid"}),
            (502, "invalid_iam_response"),
        ),
    ],
)
def test_refusals_and_malformed_replies(reply, expected):
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "iam"
        return reply

    with (
        httpx.Client(
            base_url="http://iam", follow_redirects=True, transport=httpx.MockTransport(respond)
        ) as http,
        pytest.raises(IamError) as err,
    ):
        IamClient(http).login("alice", "sample")
    assert (err.value.status_code, err.value.code) == expected
    assert "sensitive" not in str(err.value)


def test_transport_failure_has_service_unavailable_status():
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("unreachable", request=request)

    with (
        httpx.Client(base_url="http://iam", transport=httpx.MockTransport(offline)) as http,
        pytest.raises(IamError) as err,
    ):
        IamClient(http).logout("session-a")
    assert (err.value.status_code, err.value.code) == (503, "iam_unavailable")
