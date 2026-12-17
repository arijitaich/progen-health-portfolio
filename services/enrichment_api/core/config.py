"""
ProGen Healthcare AI - Enterprise Configuration Management

Implements:
- Pydantic Settings for type-safe configuration
- Environment variable loading with validation
- Hierarchical configuration with defaults
- Singleton pattern for settings access
"""

from typing import List, Optional, Dict, Any
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings
from functools import lru_cache
import os
from pathlib import Path


class CensusAPISettings(BaseSettings):
    """Census API specific configuration"""
    api_key: str = Field(default="", description="Census API Key")
    acs_year: str = Field(default="2022", description="ACS 5-Year data year")
    acs_year_1year: str = Field(default="2023", description="ACS 1-Year data year")
    acs_survey: str = Field(default="acs5", description="Default ACS survey type")
    try_acs_1year_first: bool = Field(default=True, description="Try 1-Year ACS first")
    timeout_seconds: int = Field(default=15, description="API request timeout")
    max_retries: int = Field(default=3, description="Maximum retry attempts")
    
    class Config:
        env_prefix = "CENSUS_"
        env_file = ".env"
        extra = "ignore"


class GeminiAPISettings(BaseSettings):
    """Gemini AI API specific configuration"""
    api_key: str = Field(default="", description="Gemini API Key")
    gemini_model: str = Field(default="gemini-2.5-flash", description="Model name", alias="model_name")
    max_concurrent_searches: int = Field(default=4, description="Max parallel searches")
    search_timeout_seconds: int = Field(default=120, description="Search timeout")
    json_structuring_timeout_seconds: int = Field(default=60, description="JSON structuring timeout")
    rate_limit_rpm: int = Field(default=60, description="Rate limit requests per minute")
    
    class Config:
        env_prefix = "GEMINI_"
        env_file = ".env"
        protected_namespaces = ('settings_',)
        populate_by_name = True
        extra = "ignore"
    
    @property
    def model_name(self) -> str:
        """Alias for gemini_model for backward compatibility"""
        return self.gemini_model


class CacheSettings(BaseSettings):
    """Caching configuration"""
    enabled: bool = Field(default=True, description="Enable caching")
    ttl_census_data_seconds: int = Field(default=86400, description="Census data TTL (24h)")
    ttl_live_intelligence_seconds: int = Field(default=3600, description="Live intel TTL (1h)")
    ttl_zbp_data_seconds: int = Field(default=86400, description="ZBP data TTL (24h)")
    max_cache_size: int = Field(default=10000, description="Max cache entries")
    backend: str = Field(default="memory", description="Cache backend: memory, redis")
    redis_url: Optional[str] = Field(default=None, description="Redis URL for distributed cache")
    
    class Config:
        env_prefix = "CACHE_"


class CircuitBreakerSettings(BaseSettings):
    """Circuit breaker configuration for fault tolerance"""
    failure_threshold: int = Field(default=5, description="Failures before opening")
    recovery_timeout_seconds: int = Field(default=30, description="Time before retry")
    half_open_max_calls: int = Field(default=3, description="Calls in half-open state")
    
    class Config:
        env_prefix = "CIRCUIT_BREAKER_"


class RateLimitSettings(BaseSettings):
    """Rate limiting configuration"""
    enabled: bool = Field(default=True, description="Enable rate limiting")
    requests_per_minute: int = Field(default=100, description="Global RPM limit")
    requests_per_minute_per_client: int = Field(default=30, description="Per-client RPM")
    burst_size: int = Field(default=10, description="Burst allowance")
    
    class Config:
        env_prefix = "RATE_LIMIT_"


class LoggingSettings(BaseSettings):
    """Logging configuration"""
    level: str = Field(default="INFO", description="Log level")
    format: str = Field(
        default="%(asctime)s | %(levelname)s | %(name)s | %(correlation_id)s | %(message)s",
        description="Log format"
    )
    json_format: bool = Field(default=True, description="Use JSON logging for production")
    log_file: str = Field(default="logs/enrichment_api.log", description="Log file path")
    max_file_size_mb: int = Field(default=100, description="Max log file size")
    backup_count: int = Field(default=5, description="Log file backup count")
    
    class Config:
        env_prefix = "LOG_"


class APISettings(BaseSettings):
    """API server configuration"""
    host: str = Field(default="0.0.0.0", description="API host")
    port: int = Field(default=8004, description="API port")
    workers: int = Field(default=4, description="Number of workers")
    debug: bool = Field(default=False, description="Debug mode")
    cors_origins: List[str] = Field(
        default=["*"],
        description="Allowed CORS origins"
    )
    
    class Config:
        env_prefix = "API_"


class ConnectionPoolSettings(BaseSettings):
    """HTTP connection pool settings for high concurrency"""
    max_connections: int = Field(default=100, description="Max total connections")
    max_connections_per_host: int = Field(default=20, description="Max connections per host")
    keepalive_expiry_seconds: int = Field(default=30, description="Keep-alive expiry")
    connect_timeout_seconds: float = Field(default=10.0, description="Connection timeout")
    read_timeout_seconds: float = Field(default=30.0, description="Read timeout")
    
    class Config:
        env_prefix = "POOL_"


class Settings(BaseSettings):
    """
    Main application settings - aggregates all configuration sections.
    
    Implements Singleton pattern via @lru_cache decorator on get_settings().
    """
    
    # Application metadata
    app_name: str = Field(default="ProGen Healthcare AI - Enrichment API")
    app_version: str = Field(default="2.0.0")
    environment: str = Field(default="development", description="Environment: development, staging, production")
    
    # Sub-configurations (nested settings)
    census: CensusAPISettings = Field(default_factory=CensusAPISettings)
    gemini: GeminiAPISettings = Field(default_factory=GeminiAPISettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    circuit_breaker: CircuitBreakerSettings = Field(default_factory=CircuitBreakerSettings)
    rate_limit: RateLimitSettings = Field(default_factory=RateLimitSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    api: APISettings = Field(default_factory=APISettings)
    pool: ConnectionPoolSettings = Field(default_factory=ConnectionPoolSettings)
    
    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v.lower() not in allowed:
            raise ValueError(f"Environment must be one of: {allowed}")
        return v.lower()
    
    @property
    def is_production(self) -> bool:
        return self.environment == "production"
    
    @property
    def is_development(self) -> bool:
        return self.environment == "development"
    
    def model_post_init(self, __context: Any) -> None:
        """Post-initialization validation and setup"""
        # Create log directory if needed
        log_dir = Path(self.logging.log_file).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        
        # Validate required API keys in production
        if self.is_production:
            if not self.census.api_key:
                raise ValueError("CENSUS_API_KEY is required in production")
            if not self.gemini.api_key:
                raise ValueError("GEMINI_API_KEY is required in production")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """
    Get application settings singleton.
    
    Uses LRU cache to ensure single instance across application.
    Thread-safe by default.
    """
    return Settings()


def reload_settings() -> Settings:
    """
    Force reload of settings (useful for testing).
    Clears the cache and returns fresh settings.
    """
    get_settings.cache_clear()
    return get_settings()
