"""Application-wide configuration settings."""

from pathlib import Path
from functools import lru_cache
from typing import Any

from pydantic import Field, AliasChoices
from pydantic_settings import BaseSettings, SettingsConfigDict

_CONFIG_DIR = Path(__file__).resolve()
_BACKEND_DIR = _CONFIG_DIR.parents[2]
_ROOT_DIR = _CONFIG_DIR.parents[3]
_ENV_FILES: tuple[str, ...] = (
    str(_ROOT_DIR / ".env"),
    str(_BACKEND_DIR / ".env"),
)


class Settings(BaseSettings):
    """Centralized runtime configuration."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Offer Strength Analyzer"
    openai_api_key: str | None = Field(default=None, env="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini")
    openai_timeout_seconds: float = 15.0
    reapi_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("RE_API_BASE", "REAPI_BASE_URL"),
    )
    reapi_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("RE_API_KEY", "REAPI_API_KEY"),
    )
    reapi_timeout_seconds: float = 10.0
    default_mortgage_rate: float = Field(default=0.065)
    default_mortgage_term_years: int = Field(default=30)
    default_insurance_rate: float = Field(default=0.003)
    default_maintenance_rate: float = Field(default=0.01)
    default_closing_cost_rate: float = Field(default=0.03)

@lru_cache
def get_settings() -> Settings:
    """Expose cached settings instance."""
    return Settings()
