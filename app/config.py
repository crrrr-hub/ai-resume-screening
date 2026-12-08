"""Application configuration loaded from environment / .env file.

Uses pydantic-settings so that every value can be overridden through the
environment (useful for tests and Docker deployments).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Central settings object backed by .env and environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Database
    database_url: str = (
        "mysql+pymysql://root:123456@127.0.0.1:3306/fastapidb?charset=utf8mb4"
    )
    db_echo: bool = False

    # Application
    secret_key: str = "dev-secret-change-me"
    app_name: str = "简历筛选系统"
    debug_enabled: bool = False
    session_max_age_minutes: int = 30

    # File uploads
    upload_dir: str = "uploads/resumes"
    max_file_size_mb: int = 10
    allowed_file_extensions: str = ".docx,.pdf"
    upload_rate_limit_per_minute: int = 10

    # Resume retention
    resume_retention_days: int = 90

    # Login security
    login_max_fails: int = 5
    lock_time_minutes: int = 15

    # Captcha
    captcha_ttl_seconds: int = 300

    # AI models
    ai_mock: bool = True
    ai_timeout_seconds: int = 60
    ai_max_tokens: int = 4096
    ai_max_retries: int = 3
    ai_retry_interval_seconds: int = 2

    deepseek_api_key: str = ""
    deepseek_api_url: str = "https://api.deepseek.com/v1/chat/completions"
    qwen_api_key: str = ""
    qwen_api_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    xiaomi_api_key: str = ""
    xiaomi_api_url: str = "https://api.xiaomi.com/v1/chat/completions"
    kimi_api_key: str = ""
    kimi_api_url: str = "https://api.moonshot.cn/v1/chat/completions"

    # Security / encryption of stored API keys
    api_key_enc_secret: str = "change-me-32-bytes-minimum-secret!!"

    # Logging
    log_dir: str = "logs"
    log_level: str = "INFO"

    @property
    def max_file_size_bytes(self) -> int:
        """Maximum allowed upload size in bytes."""
        return self.max_file_size_mb * 1024 * 1024

    @property
    def allowed_extensions(self) -> list[str]:
        """Parsed list of allowed file extensions (lowercase, with dot)."""
        return [e.strip().lower() for e in self.allowed_file_extensions.split(",") if e.strip()]

    @property
    def upload_path(self) -> Path:
        """Absolute path of the upload directory."""
        p = Path(self.upload_dir)
        return p if p.is_absolute() else BASE_DIR / p

    @property
    def log_path(self) -> Path:
        """Absolute path of the log directory."""
        p = Path(self.log_dir)
        return p if p.is_absolute() else BASE_DIR / p



@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
