from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):

    spoonacular_api_key: str | None = Field(
        default=None,
        validation_alias="SPOONACULAR_API_KEY"
    )

    request_timeout: int = Field(default=20, ge=1, le=120)

    api_retries: int = Field(default=3, ge=1, le=5)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()