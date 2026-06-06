from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_topic: str = "smart_home/+/status"
    mqtt_client_id: str = "smart_home_controller"

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str | None = None

    conflict_resolution_strategy: str = "last_wins"
    device_snapshot_key: str = "device:snapshot"
    conflict_history_key: str = "conflict:history"
    conflict_history_limit: int = 1000

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    class Config:
        env_file = ".env"


settings = Settings()
