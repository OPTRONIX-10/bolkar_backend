"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import citizen, official
from .config import Settings, load_settings
from .dialog.engine import Engine
from .services.claude import Claude
from .services.documents import DocumentReader
from .services.seed import seed
from .services.speech import SpeechToText
from .services.store import Store


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="Bolkar API", version="0.1.0")
    claude, store = Claude(settings), Store(settings.database)
    seed(store)
    app.state.settings = settings
    app.state.store = store
    app.state.claude = claude
    app.state.speech = SpeechToText(settings)
    app.state.engine = Engine(store, claude, DocumentReader(claude))
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
    app.include_router(citizen.router)
    app.include_router(official.router)
    return app
