import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import datasets, generate, health, images, models, tasks, tokenizers, training_sets
from .config import ALL_SET_NAME, INDEX_DB, WEB_DIST, ensure_dirs
from .core.dataset import sets
from .core.tasks import TaskRunner
from . import ws as ws_hub
from .ws import router as ws_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ensure_dirs()
    sets.init_storage(INDEX_DB, ALL_SET_NAME)
    runner = TaskRunner()
    runner.on_update = lambda task: ws_hub.broadcast_sync({"type": "task", "task": task})
    app.state.task_runner = runner
    ws_hub.set_loop(asyncio.get_running_loop())
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="PixelGenerator", lifespan=lifespan)
    app.include_router(health.router, prefix="/api")
    app.include_router(datasets.router, prefix="/api/image-sets", tags=["image-sets"])
    app.include_router(images.router, prefix="/api/images", tags=["images"])
    app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
    app.include_router(training_sets.router, prefix="/api/training-sets", tags=["training-sets"])
    app.include_router(tokenizers.router, prefix="/api/tokenizers", tags=["tokenizers"])
    app.include_router(models.router, prefix="/api/models", tags=["models"])
    app.include_router(generate.router, prefix="/api/generate", tags=["generate"])
    app.include_router(ws_router)
    if WEB_DIST.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
    return app


app = create_app()
