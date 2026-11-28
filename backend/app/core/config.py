from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de proceso. Los secretos llegan por entorno, nunca en el código."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://wms:wms@localhost:5432/wms"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False
    cookie_name: str = "wms_refresh"
    trust_proxy: bool = False
    login_max_failures: int = 5
    login_window_seconds: int = 600
    password_rounds: int = 12
    storage_backend: str = "minio"
    minio_endpoint: str = "storage:9000"
    minio_public_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "wms-evidence"
    minio_secure: bool = False
    presign_seconds: int = 900
    max_upload_bytes: int = 10 * 1024 * 1024
    cors_origins: str = "http://localhost:8080,http://localhost:5173"
    seed_password: str = ""
    enqueue_tasks: bool = True
    vertex_project: str = ""
    vertex_location: str = "us-central1"
    log_level: str = "INFO"

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_bits(cls, value: str) -> str:
        if len(value.encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET debe tener al menos 256 bits (32 bytes)")
        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def only_hs256(cls, value: str) -> str:
        # El estándar admite RS256 o HS256. Este corte usa HS256: un solo servicio
        # firma y verifica, y el secreto vive en el entorno del contenedor.
        if value != "HS256":
            raise ValueError("Este corte firma JWT con HS256")
        return value

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def access_token_seconds(self) -> int:
        return self.access_token_minutes * 60

    @property
    def refresh_token_seconds(self) -> int:
        return self.refresh_token_days * 24 * 60 * 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
