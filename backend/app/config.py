import os
import secrets
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = Path(__file__).resolve().parent.parent

# Ephemeral runtime secrets generated once per process if env vars are unset in dev.
_RUNTIME_JWT_SECRET = secrets.token_urlsafe(48)
_RUNTIME_JWT_REFRESH_SECRET = secrets.token_urlsafe(48)
_RUNTIME_TEST_RAZORPAY_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(BASE_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CodeCraft Academy API"
    ENVIRONMENT: str = "development"
    FRONTEND_ORIGIN: str = "http://localhost:3000"
    APP_URL: str = "http://localhost:3000"

    # MariaDB/MySQL URL in production; defaults to local SQLite for zero-config preview if unset.
    DATABASE_URL: str = ""

    # JWT secrets (read from env; fallback to strong random in-memory secret in dev)
    JWT_SECRET_KEY: str = ""
    JWT_REFRESH_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # OTP configuration
    OTP_EXPIRY_MINUTES: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5

    # SMTP configuration
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@codecraft.academy"
    SMTP_USE_TLS: bool = True

    # Optional Redis
    REDIS_URL: str = ""

    # Razorpay Test / Live Credentials
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    # File upload settings
    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")
    MAX_THUMBNAIL_BYTES: int = 5 * 1024 * 1024
    MAX_VIDEO_BYTES: int = 100 * 1024 * 1024
    MAX_RESOURCE_BYTES: int = 20 * 1024 * 1024

    @property
    def effective_database_url(self) -> str:
        url = (self.DATABASE_URL or "").strip()
        if not url or "change_me" in url:
            sqlite_path = BACKEND_DIR / "dev_platform.db"
            return f"sqlite:///{sqlite_path}"
        return url

    @property
    def jwt_secret(self) -> str:
        return self.JWT_SECRET_KEY.strip() or _RUNTIME_JWT_SECRET

    @property
    def jwt_refresh_secret(self) -> str:
        return self.JWT_REFRESH_SECRET_KEY.strip() or _RUNTIME_JWT_REFRESH_SECRET

    @property
    def is_razorpay_live_configured(self) -> bool:
        return bool(self.RAZORPAY_KEY_ID.strip() and self.RAZORPAY_KEY_SECRET.strip())

    @property
    def effective_razorpay_secret(self) -> str:
        return self.RAZORPAY_KEY_SECRET.strip() or _RUNTIME_TEST_RAZORPAY_SECRET

    @property
    def effective_webhook_secret(self) -> str:
        return self.RAZORPAY_WEBHOOK_SECRET.strip() or self.effective_razorpay_secret

    @property
    def allowed_origins(self) -> list[str]:
        origins = [
            self.FRONTEND_ORIGIN.strip(),
            self.APP_URL.strip(),
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
        return list(dict.fromkeys([o for o in origins if o]))


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
for sub in ("thumbnails", "videos", "resources"):
    os.makedirs(Path(settings.UPLOAD_DIR) / sub, exist_ok=True)
