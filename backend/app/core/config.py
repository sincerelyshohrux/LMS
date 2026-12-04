"""Application settings loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["local", "test", "production"] = "local"
    app_name: str = "LMS API"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://lms:lms@localhost:5432/lms"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = "lms-api"
    jwt_audience: str = "lms"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    password_change_token_ttl_minutes: int = 10

    refresh_cookie_name: str = "lms_refresh"
    refresh_cookie_secure: bool = True
    cors_origins: list[str] = ["http://localhost:5173"]

    login_max_failures: int = 5
    login_lockout_minutes: int = 15
    login_rate_per_ip_per_minute: int = 20
    login_rate_per_identifier_per_minute: int = 10

    permission_cache_ttl_seconds: int = 300

    # Object storage (S3 API). Files never touch the API disk or the database.
    # The API talks to S3_ENDPOINT_URL; browsers get presigned URLs for S3_PUBLIC_ENDPOINT_URL.
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "lms-local"
    s3_secret_key: SecretStr = SecretStr("lms-local-secret")
    s3_region: str = "us-east-1"
    s3_bucket: str = "lms-media"

    media_upload_url_ttl_seconds: int = Field(default=3 * 3600, ge=300, le=12 * 3600)
    media_download_url_ttl_seconds: int = Field(default=3600, ge=60, le=2 * 3600)
    media_multipart_threshold_bytes: int = 100 * 1024 * 1024
    media_part_size_bytes: int = Field(default=16 * 1024 * 1024, ge=5 * 1024 * 1024)
    media_pending_ttl_hours: int = 24
    media_video_max_bytes: int = 2 * 1024**3
    media_material_max_bytes: int = 50 * 1024**2
    media_video_types: list[str] = ["video/mp4", "video/webm"]
    media_material_types: list[str] = [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
        "image/png",
        "image/jpeg",
    ]
    # Prize pictures in the rewards shop.
    media_image_max_bytes: int = 5 * 1024**2
    media_image_types: list[str] = ["image/png", "image/jpeg", "image/webp"]
    # Lesson videos are transcoded to HLS (several qualities) plus a poster image by a
    # separate worker (`arq app.worker.VideoWorkerSettings`) that needs ffmpeg/ffprobe.
    media_transcode_enabled: bool = True
    media_ffmpeg_path: str = "ffmpeg"
    media_ffprobe_path: str = "ffprobe"
    media_hls_segment_seconds: int = Field(default=6, ge=2, le=20)
    media_transcode_timeout_seconds: int = Field(default=4 * 3600, ge=60)
    media_transcode_max_attempts: int = Field(default=3, ge=1, le=10)
    media_transcode_concurrency: int = Field(default=1, ge=1, le=8)
    # audit_logs and login_history are partitioned by month. The worker keeps this many
    # future months ready and drops months older than the retention windows (0 = keep all).
    audit_partitions_ahead: int = Field(default=3, ge=1, le=24)
    audit_retention_months: int = Field(default=24, ge=0)
    login_history_retention_months: int = Field(default=12, ge=0)
    notification_retention_days: int = Field(default=90, ge=1)
    # Largest request body the API accepts (files go straight to storage, never through here).
    max_request_body_bytes: int = Field(default=2 * 1024**2, ge=64 * 1024)
    # Per client IP and minute, for endpoints that need no access token.
    public_rate_per_ip_per_minute: int = Field(default=30, ge=1)
    refresh_rate_per_ip_per_minute: int = Field(default=60, ge=1)

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        """Refuse to start in production with the development defaults still in place."""
        if self.env != "production":
            return self
        problems: list[str] = []
        if not self.refresh_cookie_secure:
            problems.append("REFRESH_COOKIE_SECURE must be true")
        if self.s3_secret_key.get_secret_value() == "lms-local-secret":
            problems.append("S3_SECRET_KEY must be set")
        if self.s3_access_key == "lms-local":
            problems.append("S3_ACCESS_KEY must be set")
        secret = self.jwt_secret.get_secret_value()
        if "change-me" in secret or len(set(secret)) < 10:
            problems.append("JWT_SECRET must be a long random value")
        if "lms:lms@" in self.database_url:
            problems.append("DATABASE_URL must not use the development password")
        insecure = [o for o in self.cors_origins if not o.startswith("https://")]
        if insecure:
            problems.append(f"CORS_ORIGINS must be https:// only (got {insecure})")
        if problems:
            raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
