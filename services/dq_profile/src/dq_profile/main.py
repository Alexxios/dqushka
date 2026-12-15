"""Application assembly and lifecycle for dq_profile."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from dq_profile.routers.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    # Initialize required resources before marking this instance ready.
    app.state.ready = True
    try:
        yield
    finally:
        app.state.ready = False
        # Close application resources here.


def create_app() -> FastAPI:
    app = FastAPI(title="dq_profile", lifespan=lifespan)
    app.state.ready = False
    app.include_router(health_router)
    return app


app = create_app()
