from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Sentinel"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DOCKER_GATEWAY_URL: str = "http://docker-gateway:8001"
    PROMETHEUS_URL: str = "http://prometheus:9090"

    REQUEST_TIMEOUT: int = 10

    DATABASE_PATH: str = "/data/sentinel.db"

    # Prometheus query safety limits

    PROMQL_MAX_QUERY_LENGTH: int = 2000

    PROMQL_MAX_RANGE_SECONDS: int = 21600

    PROMQL_MIN_STEP_SECONDS: int = 5

    PROMQL_MAX_POINTS: int = 1500

    PROMQL_MAX_SERIES: int = 100

    PROMQL_MAX_RESPONSE_BYTES: int = 2 * 1024 * 1024

    PROMQL_TIMEOUT_SECONDS: int = 10

    PROMQL_MAX_CONCURRENT_QUERIES: int = 3

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
