from fastapi import FastAPI

from prism import __version__
from prism.config import Settings


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="Prism", version=__version__)
    app.state.settings = settings

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app
