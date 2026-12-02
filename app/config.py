from pathlib import Path
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore", hide_input_in_errors=True)

    DATABASE_URL: str = "sqlite:///./ttps_school.db"
    JWT_SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Seeding (only used when the matching rows do not exist yet)
    DEFAULT_ADMIN_PASSWORD: Optional[str] = None
    DEFAULT_PARENT_PASSWORD: Optional[str] = None
    SEED_DEMO_DATA: bool = False

    # Comma-separated list of frontend origins allowed to call the API
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Uploads: files live under UPLOADS_ROOT/receipts (relative paths are
    # resolved against the project folder)
    UPLOADS_ROOT: str = "uploads"
    MAX_UPLOAD_MB: int = 5

    # Receipt gate: "block" refuses uploads that are not receipts, "flag_only" accepts
    # everything but marks doubtful uploads for the bursar, "off" skips the check.
    RECEIPT_GATE: str = "block"
    # Full path to tesseract.exe if it is not on PATH (Windows default locations are tried automatically)
    TESSERACT_CMD: Optional[str] = None

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def _strong_secret(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters. Generate one with: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return v

    @field_validator("RECEIPT_GATE")
    @classmethod
    def _gate_mode(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in {"block", "flag_only", "off"}:
            raise ValueError('RECEIPT_GATE must be "block", "flag_only" or "off"')
        return v

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def uploads_root(self) -> Path:
        p = Path(self.UPLOADS_ROOT)
        return (p if p.is_absolute() else BASE_DIR / p).resolve()

    @property
    def receipts_dir(self) -> Path:
        return self.uploads_root / "receipts"


settings = Settings()
