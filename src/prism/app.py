from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from prism import __version__
from prism.classroom import Classroom
from prism.config import Settings
from prism.engines import Engines
from prism.routes import api, pages, sockets
from prism.routes.pages import WEB_DIR, RevalidatedStaticFiles
from prism.storage import Store


def create_app(settings: Settings, engines: Engines) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        store = Store(settings.database_path)
        app.state.classroom = Classroom(store, engines, settings)
        try:
            yield
        finally:
            await app.state.classroom.close()
            store.close()

    app = FastAPI(title="Prism", version=__version__, lifespan=lifespan)
    app.include_router(api.router)
    app.include_router(sockets.router)
    app.include_router(pages.router)
    app.mount("/static", RevalidatedStaticFiles(directory=WEB_DIR), name="static")
    return app
