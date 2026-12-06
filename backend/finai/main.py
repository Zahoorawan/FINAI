from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from finai.api import assistant, plans
from finai.api.routes import router
from finai.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title="FinAI API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")
    app.include_router(plans.router, prefix="/api")
    app.include_router(assistant.router, prefix="/api")

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
