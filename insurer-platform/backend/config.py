"""
ProGen Health Adherence Platform - Configuration
"""
import secrets
from pydantic import Field
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Application
    app_name: str = "ProGen Health Adherence"
    app_version: str = "1.0.0"
    debug: bool = True
    
    # Security
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))  # set SECRET_KEY to keep logins valid across restarts
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours
    
    # Database - use main database in parent folder (contains 17M+ records)
    database_url: str = "sqlite+aiosqlite:///../progen_adherence.db"
    
    # External APIs - enrichment_api runs on port 8004
    enrichment_api_url: str = "http://localhost:8004"
    
    # Google Maps Platform
    google_maps_api_key: str = ""
    
    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
