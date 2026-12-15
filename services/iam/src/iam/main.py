"""Application assembly for IAM."""

from fastapi import FastAPI

from iam.errors import install_handlers
from iam.routers.auth import router as auth_router
from iam.routers.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(title="dqushka IAM")
    install_handlers(app)
    app.include_router(auth_router)
    app.include_router(health_router)
    return app


app = create_app()
