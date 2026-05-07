"""FastAPI app construction — middleware, lifespan, and router wiring only.

Route handlers live in backend.routes.*, workers in backend.workers,
schemas in backend.schemas. This module is intentionally thin.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from .routes import agent, broll, clips, jobs, settings, system, templates
from .store_singleton import store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.init_schema()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="VidCliper AI API",
        description="Local-first job API for the VidCliper video pipeline.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for module in (system, jobs, clips, templates, agent, broll, settings):
        app.include_router(module.router)

    return app


app = create_app()
