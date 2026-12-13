from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ortam degiskenleri buradan okunur (.env dosyasi)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://telemetry:telemetry@postgres:5432/telemetry"
    redis_url: str = "redis://redis:6379/0"
    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/"
    telemetry_queue: str = "telemetry"
    alembic_database_url: str | None = None


settings = Settings()
