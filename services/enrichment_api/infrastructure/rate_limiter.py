"""
ProGen Healthcare AI - Rate Limiter Implementation

Implements:
- Token bucket algorithm for rate limiting
- Per-client and global rate limits
- Sliding window counter
- Async-compatible
- Metrics collection
"""

import asyncio
import time
from typing import Optional, Dict, Any, Callable, TypeVar
from dataclasses import dataclass, field
from functools import wraps
from collections import defaultdict
import threading
import hashlib

from core.logging import get_logger
from core.exceptions import RateLimitError

logger = get_logger(__name__)

T = TypeVar('T')


@dataclass
class RateLimiterConfig:
    """Configuration for rate limiter"""
    requests_per_minute: int = 100
    burst_size: int = 10
    per_client_rpm: Optional[int] = 30
    enable_global_limit: bool = True
    enable_per_client_limit: bool = True


class TokenBucket:
    """
    Token bucket rate limiter.
    
    Allows burst traffic while maintaining average rate.
    """
    
    def __init__(
        self,
        rate: float,  # tokens per second
        capacity: int  # max tokens (burst size)
    ):
        self.rate = rate
        self.capacity = capacity
        self.tokens = float(capacity)
        self.last_update = time.time()
        self._lock = threading.Lock()
    
    def _refill(self) -> None:
        """Refill tokens based on elapsed time"""
        now = time.time()
        elapsed = now - self.last_update
        self.tokens = min(
            self.capacity,
            self.tokens + elapsed * self.rate
        )
        self.last_update = now
    
    def acquire(self, tokens: int = 1) -> bool:
        """
        Try to acquire tokens.
        
        Returns True if successful, False if rate limited.
        """
        with self._lock:
            self._refill()
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False
    
    def get_wait_time(self, tokens: int = 1) -> float:
        """Get time to wait before tokens are available"""
        with self._lock:
            self._refill()
            
            if self.tokens >= tokens:
                return 0.0
            
            needed = tokens - self.tokens
            return needed / self.rate
    
    @property
    def available_tokens(self) -> float:
        """Get current available tokens"""
        with self._lock:
            self._refill()
            return self.tokens


class SlidingWindowCounter:
    """
    Sliding window rate limiter.
    
    More accurate than fixed windows, prevents burst at window boundaries.
    """
    
    def __init__(
        self,
        max_requests: int,
        window_seconds: int = 60
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: Dict[int, int] = defaultdict(int)
        self._lock = threading.Lock()
    
    def _current_window(self) -> int:
        """Get current window timestamp"""
        return int(time.time() / self.window_seconds)
    
    def _cleanup_old_windows(self) -> None:
        """Remove old window data"""
        current = self._current_window()
        old_keys = [k for k in self.requests if k < current - 1]
        for key in old_keys:
            del self.requests[key]
    
    def _get_request_count(self) -> float:
        """Get weighted request count across windows"""
        current = self._current_window()
        current_count = self.requests.get(current, 0)
        prev_count = self.requests.get(current - 1, 0)
        
        # Weight previous window by remaining time
        elapsed_in_current = time.time() % self.window_seconds
        weight = 1 - (elapsed_in_current / self.window_seconds)
        
        return current_count + (prev_count * weight)
    
    def acquire(self) -> bool:
        """Try to acquire a request slot"""
        with self._lock:
            self._cleanup_old_windows()
            
            if self._get_request_count() >= self.max_requests:
                return False
            
            self.requests[self._current_window()] += 1
            return True
    
    @property
    def remaining(self) -> int:
        """Get remaining requests in current window"""
        with self._lock:
            self._cleanup_old_windows()
            return max(0, int(self.max_requests - self._get_request_count()))


class RateLimiter:
    """
    Enterprise rate limiter with multiple strategies.
    
    Features:
    - Global rate limiting
    - Per-client rate limiting
    - Token bucket for burst handling
    - Sliding window for accuracy
    - Metrics collection
    """
    
    _instance: Optional['RateLimiter'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._config = RateLimiterConfig()
        self._global_limiter: Optional[SlidingWindowCounter] = None
        self._client_limiters: Dict[str, TokenBucket] = {}
        self._lock = threading.Lock()
        
        # Metrics
        self._total_requests = 0
        self._total_limited = 0
        self._client_limited: Dict[str, int] = defaultdict(int)
        
        self._initialized = True
    
    def configure(self, config: RateLimiterConfig) -> None:
        """Configure the rate limiter"""
        self._config = config
        
        if config.enable_global_limit:
            self._global_limiter = SlidingWindowCounter(
                max_requests=config.requests_per_minute,
                window_seconds=60
            )
        
        logger.info(
            "Rate limiter configured",
            extra={
                "global_rpm": config.requests_per_minute,
                "per_client_rpm": config.per_client_rpm,
                "burst_size": config.burst_size
            }
        )
    
    def _get_client_limiter(self, client_id: str) -> TokenBucket:
        """Get or create per-client rate limiter"""
        if client_id not in self._client_limiters:
            with self._lock:
                if client_id not in self._client_limiters:
                    rpm = self._config.per_client_rpm or self._config.requests_per_minute
                    self._client_limiters[client_id] = TokenBucket(
                        rate=rpm / 60.0,  # Convert to per-second
                        capacity=self._config.burst_size
                    )
        return self._client_limiters[client_id]
    
    async def acquire(
        self,
        client_id: Optional[str] = None,
        raise_on_limit: bool = True
    ) -> bool:
        """
        Acquire a rate limit slot.
        
        Args:
            client_id: Optional client identifier for per-client limiting
            raise_on_limit: Raise RateLimitError if limited
        
        Returns:
            True if acquired, False if rate limited
        
        Raises:
            RateLimitError: If raise_on_limit=True and rate limited
        """
        self._total_requests += 1
        
        # Check global limit
        if self._config.enable_global_limit and self._global_limiter:
            if not self._global_limiter.acquire():
                self._total_limited += 1
                if raise_on_limit:
                    raise RateLimitError(
                        message="Global rate limit exceeded",
                        retry_after=60,
                        limit=self._config.requests_per_minute,
                        remaining=self._global_limiter.remaining
                    )
                return False
        
        # Check per-client limit
        if self._config.enable_per_client_limit and client_id:
            limiter = self._get_client_limiter(client_id)
            if not limiter.acquire():
                self._total_limited += 1
                self._client_limited[client_id] += 1
                
                wait_time = limiter.get_wait_time()
                if raise_on_limit:
                    raise RateLimitError(
                        message=f"Rate limit exceeded for client {client_id}",
                        retry_after=int(wait_time) + 1,
                        limit=self._config.per_client_rpm,
                        remaining=0
                    )
                return False
        
        return True
    
    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics"""
        return {
            "total_requests": self._total_requests,
            "total_limited": self._total_limited,
            "limit_rate": self._total_limited / max(self._total_requests, 1),
            "global_remaining": (
                self._global_limiter.remaining 
                if self._global_limiter else None
            ),
            "active_clients": len(self._client_limiters),
            "top_limited_clients": dict(
                sorted(
                    self._client_limited.items(),
                    key=lambda x: x[1],
                    reverse=True
                )[:10]
            )
        }
    
    def reset(self) -> None:
        """Reset rate limiter state"""
        with self._lock:
            self._client_limiters.clear()
            if self._global_limiter:
                self._global_limiter = SlidingWindowCounter(
                    max_requests=self._config.requests_per_minute,
                    window_seconds=60
                )
            self._total_requests = 0
            self._total_limited = 0
            self._client_limited.clear()


# Global rate limiter
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get the global rate limiter"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def rate_limited(
    client_id_arg: Optional[str] = None,
    client_id_header: Optional[str] = "X-Client-ID"
):
    """
    Decorator to apply rate limiting to a function.
    
    Usage:
        @rate_limited(client_id_arg="user_id")
        async def process_request(user_id: str):
            ...
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            limiter = get_rate_limiter()
            
            # Extract client ID
            client_id = None
            if client_id_arg and client_id_arg in kwargs:
                client_id = str(kwargs[client_id_arg])
            
            # Acquire rate limit
            await limiter.acquire(client_id=client_id)
            
            return await func(*args, **kwargs)
        
        return wrapper
    return decorator
