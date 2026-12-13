from fastapi import FastAPI

from app.api.routes import chat, health
from app.core.config import get_settings
from app.utils.static_files import NoCacheStaticFiles


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Backend API",
        description="This is the backend API for AI services.",
        version="1.0.0",
    )
    app.include_router(health.router)
    app.include_router(chat.router)
    app.mount(
        "/ui",
        NoCacheStaticFiles(directory=get_settings().frontend_dir, html=True),
        name="ui",
    )
    return app


app = create_app()
