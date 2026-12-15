import json

import pytest
from pydantic import ValidationError

from dq_contracts import ApiError, LoginResponse


def test_login_response_masks_credential_except_on_wire():
    payload = {"access_token": "sample-opaque-token", "token_type": "bearer"}
    result = LoginResponse.model_validate(payload)
    assert payload["access_token"] not in repr(result)
    assert payload["access_token"] not in repr(result.model_dump())
    assert json.loads(result.model_dump_json()) == payload


@pytest.mark.parametrize("token,kind", [("", "bearer"), ("token", "basic")])
def test_invalid_login_response(token, kind):
    with pytest.raises(ValidationError):
        LoginResponse(access_token=token, token_type=kind)


def test_api_error_round_trip():
    error = {
        "code": "quota_exceeded",
        "message": "Quota exceeded",
        "request_id": "req-1",
        "details": {"limit": 1, "used": 1, "scopes": ["user"]},
    }
    assert ApiError.model_validate(error).model_dump(mode="json") == error
    with pytest.raises(ValidationError):
        ApiError.model_validate({k: v for k, v in error.items() if k != "request_id"})
