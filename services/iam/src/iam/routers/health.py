"""Independent liveness and a bounded database readiness probe."""

from fastapi import APIRouter

from dq_contracts import ApiError
from iam.database import REVISIONS, DatabaseUnavailableError, connect, current_revision

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", responses={503: {"model": ApiError}})
def readiness() -> dict[str, str]:
    with connect() as conn:
        if current_revision(conn) != len(REVISIONS):
            raise DatabaseUnavailableError("IAM migrations required")
    return {"status": "ready"}
