from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import datasets, generate, health, training
from .config import WEB_DIST, ensure_dirs
from .ws import router as ws_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    ensure_dirs()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="PixelGenerator", lifespan=lifespan)
    app.include_router(health.router, prefix="/api")
    app.include_router(datasets.router, prefix="/api/datasets", tags=["datasets"])
    app.include_router(training.router, prefix="/api/training", tags=["training"])
    app.include_router(generate.router, prefix="/api/generate", tags=["generate"])
    app.include_router(ws_router)
    if WEB_DIST.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
    return app


app = create_app()
