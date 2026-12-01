from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Ortam degiskenleri buradan okunur (.env dosyasi)."""

    database_url: str = "postgresql://telemetry:telemetry@postgres:5432/telemetry"
    redis_url: str = "redis://redis:6379/0"
    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/"
    telemetry_queue: str = "telemetry"

    class Config:
        env_file = ".env"


settings = Settings()
