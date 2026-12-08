import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from finai import voice
from finai.api import assistant, coaching, plans, reminders
from finai.api.routes import router
from finai.channels import whatsapp
from finai.config import get_settings


def _warm() -> None:
    # Load the categoriser's text model (about 8 s cold) and the voice stack in the background, so the
    # first ledger write or voice call does not wait for them.
    from finai.categorisation import default_model

    try:
        default_model()
    except Exception:  # noqa: BLE001 - a missing or broken model only means the slower path later
        pass
    voice.warm()


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=_warm, name="finai-warm", daemon=True).start()
    whatsapp.warn_if_unsigned()
    alerts = whatsapp.start_alerts()  # hourly WhatsApp alerts, only when WhatsApp is configured
    due = whatsapp.start_reminders()  # due reminders, checked every minute
    yield
    for task in (alerts, due):
        if task:
            task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="FinAI API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")
    app.include_router(plans.router, prefix="/api")
    app.include_router(coaching.router, prefix="/api")
    app.include_router(reminders.router, prefix="/api")
    app.include_router(assistant.router, prefix="/api")
    app.include_router(voice.router, prefix="/api")
    app.include_router(whatsapp.router, prefix="/api")

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
