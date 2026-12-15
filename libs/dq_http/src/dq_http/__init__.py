"""Synchronous IAM client for the service owner's HTTP API."""

import httpx
from pydantic import ValidationError

from dq_contracts import ApiError, LoginResponse

__version__ = "0.1.0"


class IamError(Exception):
    """Status and API error code suitable for handling at the call site."""

    def __init__(self, status_code: int, code: str) -> None:
        self.status_code = status_code
        self.code = code
        super().__init__(f"IAM request failed (HTTP {status_code})")


class IamClient:
    """Use a caller-owned HTTP client whose base URL points to IAM."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def _post(
        self,
        path: str,
        expected_status: int,
        *,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            response = self._http.post(path, json=data, headers=headers, follow_redirects=False)
        except httpx.RequestError:
            raise IamError(503, "iam_unavailable") from None
        if response.status_code == expected_status:
            return response
        if response.is_error:
            try:
                error = ApiError.model_validate_json(response.content)
            except ValidationError:
                raise IamError(response.status_code, "iam_error") from None
            raise IamError(response.status_code, error.code)
        raise IamError(502, "invalid_iam_response")

    def login(self, username: str, password: str) -> str:
        response = self._post(
            "/api/v1/auth/login", 200, data={"username": username, "password": password}
        )
        try:
            session = LoginResponse.model_validate_json(response.content)
        except ValidationError:
            raise IamError(502, "invalid_iam_response") from None
        return session.access_token.get_secret_value()

    def logout(self, token: str) -> None:
        self._post("/api/v1/auth/logout", 204, headers={"Authorization": f"Bearer {token}"})
