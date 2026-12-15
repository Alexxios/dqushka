"""Public errors omit request bodies, authorization headers and database diagnostics."""

from collections.abc import Mapping
from http import HTTPStatus
from uuid import uuid4

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from dq_contracts import ApiError
from iam.database import DatabaseUnavailableError


def error_response(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    error = ApiError(code=code, message=message, details={}, request_id=str(uuid4()))
    return JSONResponse(
        error.model_dump(mode="json"),
        status_code=status,
        headers={"Cache-Control": "no-store", "X-Request-ID": error.request_id, **(headers or {})},
    )


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "invalid_request", "Invalid request body.")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(
            exc.status_code, "http_error", HTTPStatus(exc.status_code).phrase, exc.headers
        )

    @app.exception_handler(DatabaseUnavailableError)
    @app.exception_handler(psycopg.Error)
    async def unavailable(request: Request, exc: Exception) -> JSONResponse:
        return error_response(503, "iam_unavailable", "IAM storage is unavailable.")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        return error_response(500, "internal_error", "Internal server error.")
