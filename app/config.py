import secrets
from pydantic import Field
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str
    DEFAULT_PARENT_PASSWORD: str
    DEFAULT_ADMIN_PASSWORD: str | None = None
    JWT_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(32))

    class Config:
        env_file = ".env"

settings = Settings()