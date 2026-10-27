from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Sistema de Gestión Odontológica"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    # Zona horaria con la que se interpretan los horarios semanales del personal (spec 17).
    app_timezone: str = "America/Lima"
    database_url: str


@lru_cache
def get_settings() -> Settings:
    return Settings()
