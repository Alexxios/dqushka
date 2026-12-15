"""Public INT-11 login and logout."""

from ipaddress import IPv6Address, ip_address
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from dq_contracts import ApiError, LoginResponse
from iam import auth
from iam.database import DatabaseUnavailableError
from iam.errors import error_response

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=auth.USERNAME_PATTERN)
    password: SecretStr = Field(min_length=1, max_length=auth.MAX_PASSWORD_LENGTH)

    @field_validator("password")
    @classmethod
    def valid_unicode(cls, password: SecretStr) -> SecretStr:
        password.get_secret_value().encode("utf-8")
        return password


@router.post(
    "/login",
    response_model=LoginResponse,
    responses={status: {"model": ApiError} for status in (401, 422, 429, 503)},
)
def login(body: LoginRequest, request: Request, response: Response) -> LoginResponse | JSONResponse:
    if request.client is None:
        raise DatabaseUnavailableError("Client address unavailable")
    try:
        address = ip_address(request.client.host)
        if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
    except ValueError:
        raise DatabaseUnavailableError("Client address unavailable") from None
    try:
        token = auth.login(body.username, body.password, address)
    except auth.LoginLimitedError:
        return error_response(429, "login_limited", "Too many failed logins. Try again later.")
    if token is None:
        return error_response(401, "invalid_credentials", "Invalid username or password.")
    response.headers["Cache-Control"] = "no-store"
    # FastAPI serializes the masked model only at the HTTP response boundary.
    return LoginResponse(access_token=token, token_type="bearer")


@router.post(
    "/logout",
    status_code=204,
    response_class=Response,
    responses={status: {"model": ApiError} for status in (401, 503)},
)
def logout(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Response:
    if credentials is None or not auth.logout(credentials.credentials):
        return error_response(
            401, "invalid_session", "Invalid or expired session.", {"WWW-Authenticate": "Bearer"}
        )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
