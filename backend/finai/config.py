from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="FINAI_", extra="ignore")

    database_url: str = "postgresql+psycopg://finai:finai@localhost:5432/finai"
    jwt_secret: str = "dev-only-secret-change-me-in-your-env-file"
    jwt_ttl_minutes: int = 60 * 24 * 7
    cors_origins: list[str] = ["http://localhost:8081", "http://localhost:19006"]
    gemini_api_key: str | None = None
    categoriser_model_dir: Path = Path(__file__).resolve().parents[2] / "models" / "categoriser"


@lru_cache
def get_settings() -> Settings:
    return Settings()
