from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="FINAI_", extra="ignore")

    database_url: str = "postgresql+psycopg://finai:finai@localhost:5432/finai"
    jwt_secret: str = "dev-only-secret-change-me-in-your-env-file"
    jwt_ttl_minutes: int = 60 * 24 * 7
    cors_origins: list[str] = ["http://localhost:8081", "http://localhost:19006"]
    # Live voice: STUN servers so the API can tell the browser its public address when it runs behind NAT
    # (a cloud VM). An empty list keeps host-only candidates, which is enough on localhost.
    voice_ice_servers: list[str] = ["stun:stun.l.google.com:19302"]
    gemini_api_key: str | None = None
    # Stable, free-tier and quick (about 1 s a step). gemini-3.8-flash timed out on the free tier
    # when measured on 2026-12-06 (ADR 0010), so it is only the fallback.
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.8-flash"  # used when the main model fails or is overloaded
    gemini_timeout_seconds: float = 30.0
    gemini_min_interval_seconds: float = 0.0  # spacing between requests; FinAI-Bench raises it for the free tier
    # Live voice (milestone 7): Gemini Live native audio, free tier. Voices: Kore, Charon, Puck, Aoede, ...
    gemini_live_model: str = "gemini-4-live"
    gemini_live_voice: str = "Kore"
    gemini_live_api_version: str = "v1alpha"  # the Live API (bidiGenerateContent) answers 404 on v1beta and v1 for this key
    # WhatsApp (milestone 8): Meta WhatsApp Cloud API. Empty values turn the channel off.
    wa_access_token: str | None = None
    wa_phone_number_id: str | None = None
    wa_verify_token: str | None = None  # any random string; the same one goes in Meta's webhook settings
    wa_app_secret: str | None = None  # signs every webhook call (X-Hub-Signature-256)
    wa_graph_version: str = "v26.0"
    # Development only: accept unsigned webhook calls while there is no app secret. Ignored once the secret is set.
    wa_allow_unsigned: bool = False
    wa_alert_template: str | None = None  # an approved template for alerts outside the 24-hour window
    wa_alert_template_language: str = "en"
    timezone: str = "Asia/Karachi"  # reminders are set and sent in this time zone
    categoriser_model_dir: Path = Path(__file__).resolve().parents[2] / "models" / "categoriser"


@lru_cache
def get_settings() -> Settings:
    return Settings()
