from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional

DEFAULT_JWT_SECRET = "super-secret-key-change-this-in-production-1234567890"
DEFAULT_ADMIN_PASSWORD = "Pass@123"


class Settings(BaseSettings):
    PROJECT_NAME: str = "Exam Portal API"
    API_V1_STR: str = "/auth"

    # "production" refuses to start with default secrets and only allows FRONTEND_ORIGINS
    ENVIRONMENT: str = "development"
    # Comma-separated site addresses allowed to call the API, e.g. https://my-exam.onrender.com
    FRONTEND_ORIGINS: str = ""

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def frontend_origins(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.FRONTEND_ORIGINS.split(",") if o.strip()]

    JWT_SECRET_KEY: str = DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RESET_TOKEN_EXPIRE_MINUTES: int = 15
    # Log the user out after this many minutes without mouse/keyboard activity.
    # Leave unset to use ACCESS_TOKEN_EXPIRE_MINUTES.
    SESSION_IDLE_TIMEOUT_MINUTES: Optional[int] = None

    @property
    def idle_timeout_seconds(self) -> int:
        minutes = self.SESSION_IDLE_TIMEOUT_MINUTES or self.ACCESS_TOKEN_EXPIRE_MINUTES
        return int(minutes * 60)

    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/exam_portal_db"

    JUDGE0_BASE_URL: str = "https://ce.judge0.com"
    JUDGE0_API_KEY: Optional[str] = None
    JUDGE0_RAPIDAPI_HOST: Optional[str] = None
    JUDGE0_TIMEOUT_SECONDS: int = 30
    JUDGE0_POLL_INTERVAL_SECONDS: float = 1.0
    JUDGE0_MAX_POLL_ATTEMPTS: int = 25
    EXECUTION_PROVIDER: str = "judge0"

    # Email configuration. With BREVO_API_KEY set, mail goes through Brevo's HTTPS API
    # (needed on Render's free plan, which blocks SMTP ports); otherwise SMTP is used.
    # SMTP_FROM_EMAIL and SMTP_FROM_NAME set the sender in both cases.
    BREVO_API_KEY: Optional[str] = None
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    SMTP_FROM_NAME: str = "Examination Portal"
    SMTP_USE_TLS: bool = True

    # OTP Configuration
    OTP_EXPIRE_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 3
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    # After this many OTPs to one email within the block period, refuse more for that period
    OTP_MAX_REQUESTS: int = 3
    OTP_BLOCK_MINUTES: int = 60

    # AI question generation (Google Gemini). Create the key at https://aistudio.google.com/apikey
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.8-flash"

    # Camera monitoring, for exams with the camera switch on
    CAMERA_MAX_WARNINGS: int = 3
    CAMERA_PHOTO_MAX_BYTES: int = 100_000
    CAMERA_PHOTO_RETENTION_DAYS: int = 30

    # Activity logs older than this are deleted automatically
    ACTIVITY_LOG_RETENTION_DAYS: int = 60

    # Default Admin Configuration
    ADMIN_PASSWORD: str = DEFAULT_ADMIN_PASSWORD

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        # Some hosts hand out postgres:// URLs, which SQLAlchemy no longer accepts
        value = value.strip()
        if value.startswith("postgres://"):
            return "postgresql://" + value[len("postgres://"):]
        return value

    @model_validator(mode="after")
    def _require_production_secrets(self):
        if not self.is_production:
            return self
        problems = []
        if len(self.JWT_SECRET_KEY) < 32 or self.JWT_SECRET_KEY.startswith(("super-secret-key", "change-this")):
            problems.append("JWT_SECRET_KEY must be a random value of at least 32 characters")
        if len(self.ADMIN_PASSWORD) < 12:
            problems.append("ADMIN_PASSWORD must be at least 12 characters")
        if "localhost" in self.DATABASE_URL or "127.0.0.1" in self.DATABASE_URL:
            problems.append("DATABASE_URL still points at localhost")
        if not self.frontend_origins:
            problems.append("FRONTEND_ORIGINS must list the frontend address")
        if problems:
            raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # Never print rejected secrets in startup logs
        hide_input_in_errors=True,
    )


settings = Settings()
