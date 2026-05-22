from __future__ import annotations

import logging

from fastapi import FastAPI

from app.config import get_settings
from app.routes import chat, index, ingest


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    app = FastAPI(title="Wiki RAG Chat", version="0.1.0")
    app.include_router(index.router)
    app.include_router(ingest.router)
    app.include_router(chat.router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.app_host, port=settings.app_port, reload=False)
