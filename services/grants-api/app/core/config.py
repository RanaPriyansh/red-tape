from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "redtape-grants-api"
    log_level: str = "INFO"

    # Database and cache
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/redtape"
    redis_url: str = "redis://localhost:6379/0"

    # Object storage (S3-compatible: Cloudflare R2, MinIO, AWS S3)
    s3_endpoint_url: str = ""
    s3_region: str = "auto"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_bucket: str = "redtape-documents"
    s3_public_base_url: str = ""
    s3_use_path_style: bool = True

    # Feature flags
    enable_portal_automation: bool = False

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
