"""FastAPI entrypoint for ForgeAI Platform."""

from __future__ import annotations

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.platform_routes import platform_router
from backend.core.logging_config import get_logger
from backend.db.database import init_db
from backend.services.platform_service import get_platform_service

logger = get_logger("forgeai.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    get_platform_service().seed_committed_demos_if_empty()
    logger.info("ForgeAI SQLite database initialized and FastAPI platform ready.")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="ForgeAI — The Agent That Builds Agents",
        description="React + FastAPI AI Agent Engineering Platform with SQLite persistence, groundability checking, automated judging, and bounded optimization.",
        version="2.0.0",
        lifespan=lifespan,
    )
    extra_origins = [
        o.strip().rstrip("/")
        for o in os.getenv("CORS_ORIGINS", "").split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
            *extra_origins,
        ],
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(platform_router)
    return app


app = create_app()


@app.get("/health")
def root_health() -> dict[str, str]:
    return {"status": "ok", "service": "ForgeAI"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
