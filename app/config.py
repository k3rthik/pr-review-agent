from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    github_webhook_secret: SecretStr = Field(min_length=16)
    database_url: SecretStr


@lru_cache
def get_settings() -> Settings:
    return Settings()
