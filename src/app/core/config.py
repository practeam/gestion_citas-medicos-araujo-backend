from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Sistema de Gestión Odontológica"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    app_timezone: str = "America/Lima"
    database_url: str

    # Seguridad (módulo `auth`). Solo algoritmos HMAC: el cliente nunca elige el algoritmo.
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=60, gt=0)
    cors_allowed_origins: str = "*"

    # Credenciales iniciales del administrador (solo las usa el bootstrap, nunca para restablecer).
    admin_email: str = "admin@amin.com"
    admin_password: str = "admin123"

    # WhatsApp Business Cloud API (módulo `whatsapp`). Un único número compartido por la clínica.
    # Vacío = integración sin configurar: el webhook y el envío responden 503, el resto de la API funciona.
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_api_version: str = ""

    # Recordatorios de citas (módulo `reminders`). En modo de prueba se envía una plantilla genérica
    # (`hello_world`, sin parámetros) en lugar de la plantilla definitiva aprobada por Meta.
    whatsapp_reminder_test_mode: bool = True
    whatsapp_reminder_test_template: str = "hello_world"
    whatsapp_reminder_test_language: str = "en_US"  # `hello_world` solo existe en inglés
    whatsapp_reminder_template: str = "appointment_reminder"
    whatsapp_reminder_language: str = "es"
    reminder_worker_poll_seconds: int = Field(default=5, gt=0)

    # Agente conversacional (módulo `agent`, spec 29). Deshabilitado por defecto: sin cambios de comportamiento.
    agent_enabled: bool = False
    agent_default_handler: Literal["ai", "staff"] = "ai"  # responsable de las conversaciones nuevas del webhook
    agent_model_provider: Literal["bedrock", "anthropic", "openai", "deepseek", "kimi", "gemini", "ollama", "litellm"] = "anthropic"
    agent_model_id: str = ""
    agent_api_key: str = ""
    agent_api_base_url: str = ""
    agent_temperature: float = Field(default=0.2, ge=0, le=2)
    agent_max_tokens: int = Field(default=800, gt=0)
    agent_timeout_seconds: int = Field(default=60, gt=0)
    agent_max_tool_iterations: int = Field(default=6, gt=0)
    agent_history_messages: int = Field(default=30, gt=0)
    agent_debounce_seconds: float = Field(default=3, ge=0)
    agent_max_attempts: int = Field(default=3, gt=0)
    agent_lock_timeout_seconds: int = Field(default=120, gt=0)
    agent_orphan_after_seconds: int = Field(default=60, gt=0)
    agent_worker_poll_seconds: float = Field(default=2, gt=0)
    agent_max_replies_per_hour: int = Field(default=20, gt=0)

    # Agendamiento de citas por el agente (spec 30). Sin roles ni especialidades configurados, el agente
    # no ofrece horarios: nadie es «agendable» hasta que se indique quién atiende por esta vía.
    agent_bookable_roles: str = ""  # nombres de rol separados por comas
    agent_bookable_specialties: str = ""  # nombres de especialidad separados por comas
    agent_show_prices: bool = False
    agent_min_lead_minutes: int = Field(default=120, ge=0)
    agent_max_advance_days: int = Field(default=60, gt=0)
    agent_max_active_appointments: int = Field(default=3, gt=0)
    agent_max_bookings_per_day: int = Field(default=3, gt=0)
    agent_default_appointment_minutes: int = Field(default=30, gt=0)
    agent_slot_step_minutes: int = Field(default=30, gt=0)
    agent_slot_ttl_minutes: int = Field(default=15, gt=0)
    agent_slot_search_days: int = Field(default=7, gt=0)
    agent_max_verification_attempts: int = Field(default=3, gt=0)
    # Cancelar y reprogramar por WhatsApp (spec 31).
    agent_change_min_notice_minutes: int = Field(default=60, ge=0)
    agent_max_changes_per_day: int = Field(default=3, gt=0)

    # Cloudflare R2 (compatible con S3). Bucket privado: los archivos solo se sirven a través del backend.
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    r2_region: str = "auto"
    r2_endpoint_url: str = ""

    @property
    def bookable_roles(self) -> list[str]:
        return [name.strip() for name in self.agent_bookable_roles.split(",") if name.strip()]

    @property
    def bookable_specialties(self) -> list[str]:
        return [name.strip() for name in self.agent_bookable_specialties.split(",") if name.strip()]

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @property
    def r2_endpoint(self) -> str:
        """`R2_ENDPOINT_URL` o, si falta, el formato oficial `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`."""
        if self.r2_endpoint_url:
            return self.r2_endpoint_url
        return f"https://{self.r2_account_id}.r2.cloudflarestorage.com" if self.r2_account_id else ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
