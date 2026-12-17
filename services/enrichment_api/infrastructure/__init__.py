"""
ProGen Healthcare AI - Infrastructure Module

Contains cross-cutting concerns:
- HTTP Client Pool (Connection pooling)
- Cache Manager (In-memory and Redis)
- Circuit Breaker (Fault tolerance)
- Rate Limiter (Traffic control)
"""

from .http_client import HTTPClientPool, get_http_client
from .cache import CacheManager, cache_result, get_cache
from .circuit_breaker import CircuitBreaker, CircuitBreakerRegistry, circuit_protected
from .rate_limiter import RateLimiter, rate_limited, get_rate_limiter

__all__ = [
    "HTTPClientPool",
    "get_http_client",
    "CacheManager",
    "cache_result",
    "get_cache",
    "CircuitBreaker",
    "CircuitBreakerRegistry",
    "circuit_protected",
    "RateLimiter",
    "rate_limited",
    "get_rate_limiter",
]
