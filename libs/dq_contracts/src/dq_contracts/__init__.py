"""Wire contracts shared by the dqushka APIs and their clients."""

from typing import Literal

from pydantic import BaseModel, Field, JsonValue, SecretStr, field_serializer

__version__ = "0.1.0"


class ApiError(BaseModel):
    """Public error envelope returned by service APIs."""

    code: str = Field(min_length=1)
    message: str
    details: dict[str, JsonValue]
    request_id: str = Field(min_length=1)


class LoginResponse(BaseModel):
    """An opaque bearer credential returned only on a successful login."""

    access_token: SecretStr = Field(min_length=1)
    token_type: Literal["bearer"]

    @field_serializer("access_token", when_used="json")
    def serialize_token(self, value: SecretStr) -> str:
        # The HTTP response carries the token. Python dumps and repr keep it masked.
        return value.get_secret_value()
