"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for ReRoute backend."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ReRoute Emergency Relief Coordinator"
    google_cloud_project: str = Field(default="", alias="GOOGLE_CLOUD_PROJECT")
    google_cloud_location: str = Field(default="asia-southeast1", alias="GOOGLE_CLOUD_LOCATION")
    use_vertex_ai: bool = Field(default=True, alias="USE_VERTEX_AI")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_triage_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_TRIAGE_MODEL")
    gemini_planner_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_PLANNER_MODEL")

    storage_backend: str = Field(default="memory", alias="STORAGE_BACKEND")
    firestore_collection_prefix: str = Field(
        default="reroute", alias="FIRESTORE_COLLECTION_PREFIX"
    )

    disable_ai: bool = Field(default=False, alias="DISABLE_AI")
    rate_limit_per_minute: int = Field(default=60, ge=5, le=600, alias="RATE_LIMIT_PER_MINUTE")
    max_request_chars: int = Field(default=600, ge=50, le=2000, alias="MAX_REQUEST_CHARS")
    weather_cache_seconds: int = Field(default=600, ge=60, le=3600, alias="WEATHER_CACHE_SECONDS")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    port: int = Field(default=8080, ge=1, le=65535, alias="PORT")


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
