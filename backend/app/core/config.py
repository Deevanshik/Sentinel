from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Sentinel"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DOCKER_GATEWAY_URL: str = "http://docker-gateway:8001"
    PROMETHEUS_URL: str = "http://prometheus:9090"

    REQUEST_TIMEOUT: int = 10

    DATABASE_PATH: str = "/data/sentinel.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
