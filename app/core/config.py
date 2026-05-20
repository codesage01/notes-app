from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    SECRET_KEY: str = "change-me-in-production-use-32-chars-minimum"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    DATABASE_URL: str = "sqlite:///./notes.db"
    RATE_LIMIT_PER_MINUTE: int = 60
    APP_NAME: str = "NotesApp"
    APP_VERSION: str = "1.0.0"
    TESTING: bool = False  # Set True in tests to bypass rate limiting

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()
