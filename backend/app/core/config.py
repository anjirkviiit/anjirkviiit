from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SalonPro AI Enterprise"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://salonpro:salonpro@localhost:5432/salonpro"
    jwt_secret: str = Field(default="development-secret-change-me-now", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 480
    loyalty_points_per_currency: float = 1.0
    loyalty_redemption_value: float = 0.01
    cors_origins: list[str] = ["http://localhost"]
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_from_number: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_access_token: str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_prefix="SALONPRO_", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
