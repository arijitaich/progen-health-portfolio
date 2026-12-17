"""
ProGen Healthcare AI - Caching Infrastructure

Implements:
- In-memory LRU cache with TTL
- Optional Redis backend for distributed caching
- Cache decorator for easy function caching
- Cache statistics and monitoring
"""

import asyncio
import hashlib
import json
import time
from typing import Optional, Dict, Any, Callable, TypeVar, Union
from functools import wraps
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
import threading

from core.logging import get_logger
from core.exceptions import CacheError

logger = get_logger(__name__)

T = TypeVar('T')


@dataclass
class CacheEntry:
    """Single cache entry with metadata"""
    key: str
    value: Any
    created_at: float
    ttl_seconds: int
    access_count: int = 0
    last_accessed: float = field(default_factory=time.time)
    
    @property
    def is_expired(self) -> bool:
        return time.time() > self.created_at + self.ttl_seconds
    
    def touch(self) -> None:
        """Update access time and count"""
        self.access_count += 1
        self.last_accessed = time.time()


class LRUCache:
    """
    Thread-safe LRU cache with TTL support.
    
    Uses OrderedDict for O(1) LRU operations.
    """
    
    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        with self._lock:
            entry = self._cache.get(key)
            
            if entry is None:
                self._misses += 1
                return None
            
            if entry.is_expired:
                del self._cache[key]
                self._misses += 1
                return None
            
            # Move to end (most recently used)
            self._cache.move_to_end(key)
            entry.touch()
            self._hits += 1
            return entry.value
    
    def set(self, key: str, value: Any, ttl_seconds: int = 3600) -> None:
        """Set value in cache"""
        with self._lock:
            # Remove if exists
            if key in self._cache:
                del self._cache[key]
            
            # Evict oldest if at capacity
            while len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
            
            # Add new entry
            self._cache[key] = CacheEntry(
                key=key,
                value=value,
                created_at=time.time(),
                ttl_seconds=ttl_seconds
            )
    
    def delete(self, key: str) -> bool:
        """Delete key from cache"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False
    
    def clear(self) -> None:
        """Clear all cache entries"""
        with self._lock:
            self._cache.clear()
    
    def cleanup_expired(self) -> int:
        """Remove expired entries, return count removed"""
        with self._lock:
            expired_keys = [
                k for k, v in self._cache.items()
                if v.is_expired
            ]
            for key in expired_keys:
                del self._cache[key]
            return len(expired_keys)
    
    @property
    def stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        with self._lock:
            total = self._hits + self._misses
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": self._hits / max(total, 1),
                "utilization": len(self._cache) / self.max_size
            }


class CacheManager:
    """
    High-level cache manager with multiple backends.
    
    Supports:
    - In-memory LRU cache
    - Redis (optional, for distributed caching)
    - Automatic key generation
    - Namespace support
    """
    
    _instance: Optional['CacheManager'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._memory_cache = LRUCache(max_size=10000)
        self._redis_client = None
        self._enabled = True
        self._default_ttl = 3600
        self._initialized = True
        self._cleanup_task: Optional[asyncio.Task] = None
    
    def configure(
        self,
        enabled: bool = True,
        max_size: int = 10000,
        default_ttl: int = 3600,
        redis_url: Optional[str] = None
    ) -> None:
        """Configure the cache manager"""
        self._enabled = enabled
        self._default_ttl = default_ttl
        self._memory_cache = LRUCache(max_size=max_size)
        
        if redis_url:
            try:
                import redis.asyncio as redis
                self._redis_client = redis.from_url(redis_url)
                logger.info("Redis cache backend configured", extra={"url": redis_url})
            except ImportError:
                logger.warning("Redis package not installed, using memory cache only")
            except Exception as e:
                logger.error(f"Failed to connect to Redis: {e}")
    
    def _generate_key(self, namespace: str, *args, **kwargs) -> str:
        """Generate cache key from arguments"""
        key_data = {
            "namespace": namespace,
            "args": args,
            "kwargs": kwargs
        }
        key_json = json.dumps(key_data, sort_keys=True, default=str)
        return f"{namespace}:{hashlib.md5(key_json.encode()).hexdigest()}"
    
    async def get(
        self,
        key: str,
        namespace: str = "default"
    ) -> Optional[Any]:
        """Get value from cache"""
        if not self._enabled:
            return None
        
        full_key = f"{namespace}:{key}"
        
        # Try memory cache first
        value = self._memory_cache.get(full_key)
        if value is not None:
            return value
        
        # Try Redis if available
        if self._redis_client:
            try:
                data = await self._redis_client.get(full_key)
                if data:
                    value = json.loads(data)
                    # Populate memory cache
                    self._memory_cache.set(full_key, value, self._default_ttl)
                    return value
            except Exception as e:
                logger.warning(f"Redis get error: {e}")
        
        return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl_seconds: Optional[int] = None,
        namespace: str = "default"
    ) -> None:
        """Set value in cache"""
        if not self._enabled:
            return
        
        full_key = f"{namespace}:{key}"
        ttl = ttl_seconds or self._default_ttl
        
        # Set in memory cache
        self._memory_cache.set(full_key, value, ttl)
        
        # Set in Redis if available
        if self._redis_client:
            try:
                await self._redis_client.setex(
                    full_key,
                    ttl,
                    json.dumps(value, default=str)
                )
            except Exception as e:
                logger.warning(f"Redis set error: {e}")
    
    async def delete(self, key: str, namespace: str = "default") -> None:
        """Delete key from cache"""
        full_key = f"{namespace}:{key}"
        
        self._memory_cache.delete(full_key)
        
        if self._redis_client:
            try:
                await self._redis_client.delete(full_key)
            except Exception as e:
                logger.warning(f"Redis delete error: {e}")
    
    async def clear_namespace(self, namespace: str) -> None:
        """Clear all keys in a namespace"""
        # For memory cache, we need to iterate
        # This is O(n) but namespaces are typically cleared rarely
        with self._memory_cache._lock:
            keys_to_delete = [
                k for k in self._memory_cache._cache.keys()
                if k.startswith(f"{namespace}:")
            ]
            for key in keys_to_delete:
                del self._memory_cache._cache[key]
        
        if self._redis_client:
            try:
                cursor = 0
                while True:
                    cursor, keys = await self._redis_client.scan(
                        cursor=cursor,
                        match=f"{namespace}:*",
                        count=100
                    )
                    if keys:
                        await self._redis_client.delete(*keys)
                    if cursor == 0:
                        break
            except Exception as e:
                logger.warning(f"Redis clear namespace error: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        return {
            "enabled": self._enabled,
            "memory_cache": self._memory_cache.stats,
            "redis_available": self._redis_client is not None
        }
    
    async def start_cleanup_task(self, interval_seconds: int = 300) -> None:
        """Start background cleanup task"""
        async def cleanup_loop():
            while True:
                await asyncio.sleep(interval_seconds)
                try:
                    removed = self._memory_cache.cleanup_expired()
                    if removed > 0:
                        logger.debug(f"Cache cleanup removed {removed} expired entries")
                except Exception as e:
                    logger.error(f"Cache cleanup error: {e}")
        
        self._cleanup_task = asyncio.create_task(cleanup_loop())
    
    async def stop_cleanup_task(self) -> None:
        """Stop background cleanup task"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass


# Global cache instance
_cache_manager: Optional[CacheManager] = None


def get_cache() -> CacheManager:
    """Get the global cache manager"""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
    return _cache_manager


def cache_result(
    ttl_seconds: int = 3600,
    namespace: str = "default",
    key_prefix: Optional[str] = None
):
    """
    Decorator to cache function results.
    
    Usage:
        @cache_result(ttl_seconds=3600, namespace="census")
        async def get_census_data(zip_code: str):
            ...
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            cache = get_cache()
            
            # Generate cache key
            prefix = key_prefix or func.__name__
            key_data = json.dumps({"args": args, "kwargs": kwargs}, sort_keys=True, default=str)
            cache_key = f"{prefix}:{hashlib.md5(key_data.encode()).hexdigest()}"
            
            # Try cache first
            cached = await cache.get(cache_key, namespace=namespace)
            if cached is not None:
                logger.debug(f"Cache hit for {func.__name__}", extra={"key": cache_key})
                return cached
            
            # Execute function
            result = await func(*args, **kwargs)
            
            # Cache result
            await cache.set(cache_key, result, ttl_seconds=ttl_seconds, namespace=namespace)
            logger.debug(f"Cached result for {func.__name__}", extra={"key": cache_key, "ttl": ttl_seconds})
            
            return result
        
        return wrapper
    return decorator


# Aliases for backward compatibility
get_cache_manager = get_cache
cached = cache_result
