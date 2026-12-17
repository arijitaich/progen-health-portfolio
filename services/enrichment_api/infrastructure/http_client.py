"""
ProGen Healthcare AI - HTTP Client Pool

Implements:
- Connection pooling for high-concurrency HTTP requests
- Automatic retry with exponential backoff
- Request/Response logging
- Metrics collection
- Singleton pattern for shared client
"""

import httpx
import asyncio
from typing import Optional, Dict, Any, Union
from functools import lru_cache
from contextlib import asynccontextmanager
import time

from core.logging import get_logger, PerformanceLogger
from core.exceptions import ExternalAPIError, TimeoutError as ProGenTimeoutError

logger = get_logger(__name__)


class HTTPClientPool:
    """
    Enterprise-grade HTTP client pool with connection reuse.
    
    Features:
    - Connection pooling for efficiency
    - Automatic retry with exponential backoff
    - Request/response logging
    - Configurable timeouts
    - Health monitoring
    """
    
    _instance: Optional['HTTPClientPool'] = None
    _lock = asyncio.Lock()
    
    def __init__(
        self,
        max_connections: int = 100,
        max_connections_per_host: int = 20,
        connect_timeout: float = 10.0,
        read_timeout: float = 30.0,
        keepalive_expiry: float = 30.0,
        max_retries: int = 3,
        retry_backoff_factor: float = 0.5
    ):
        self.max_connections = max_connections
        self.max_connections_per_host = max_connections_per_host
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.keepalive_expiry = keepalive_expiry
        self.max_retries = max_retries
        self.retry_backoff_factor = retry_backoff_factor
        
        self._client: Optional[httpx.AsyncClient] = None
        self._request_count = 0
        self._error_count = 0
        self._total_request_time = 0.0
    
    async def _ensure_client(self) -> httpx.AsyncClient:
        """Ensure HTTP client is initialized"""
        if self._client is None or self._client.is_closed:
            limits = httpx.Limits(
                max_connections=self.max_connections,
                max_keepalive_connections=self.max_connections_per_host,
                keepalive_expiry=self.keepalive_expiry
            )
            
            timeout = httpx.Timeout(
                connect=self.connect_timeout,
                read=self.read_timeout,
                write=self.read_timeout,
                pool=self.connect_timeout
            )
            
            self._client = httpx.AsyncClient(
                limits=limits,
                timeout=timeout,
                follow_redirects=True,
                http2=False  # Disabled - requires h2 package
            )
            logger.info(
                "HTTP client pool initialized",
                extra={
                    "max_connections": self.max_connections,
                    "max_per_host": self.max_connections_per_host
                }
            )
        
        return self._client
    
    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None,
        retry: bool = True,
        raise_for_status: bool = True
    ) -> httpx.Response:
        """
        Make an HTTP request with automatic retry and logging.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            url: Request URL
            params: Query parameters
            json: JSON body
            headers: Request headers
            timeout: Override default timeout
            retry: Enable automatic retry
            raise_for_status: Raise exception on 4xx/5xx
        
        Returns:
            httpx.Response object
        
        Raises:
            ExternalAPIError: On request failure
            TimeoutError: On timeout
        """
        client = await self._ensure_client()
        
        request_timeout = timeout or self.read_timeout
        retries = self.max_retries if retry else 0
        last_exception: Optional[Exception] = None
        
        for attempt in range(retries + 1):
            start_time = time.perf_counter()
            
            try:
                with PerformanceLogger(f"http_{method.lower()}", logger) as perf:
                    perf.add_metric("url", url)
                    perf.add_metric("attempt", attempt + 1)
                    
                    response = await client.request(
                        method=method,
                        url=url,
                        params=params,
                        json=json,
                        headers=headers,
                        timeout=request_timeout if timeout else None
                    )
                    
                    perf.add_metric("status_code", response.status_code)
                    self._request_count += 1
                    self._total_request_time += time.perf_counter() - start_time
                    
                    if raise_for_status:
                        response.raise_for_status()
                    
                    return response
                    
            except httpx.TimeoutException as e:
                last_exception = e
                self._error_count += 1
                logger.warning(
                    f"Request timeout (attempt {attempt + 1}/{retries + 1})",
                    extra={"url": url, "timeout": request_timeout}
                )
                
            except httpx.HTTPStatusError as e:
                last_exception = e
                self._error_count += 1
                
                # Don't retry on client errors (4xx)
                if 400 <= e.response.status_code < 500:
                    raise ExternalAPIError(
                        message=f"HTTP {e.response.status_code}: {e.response.text[:200]}",
                        api_name=url,
                        status_code=e.response.status_code,
                        response_body=e.response.text
                    )
                
                logger.warning(
                    f"Request failed (attempt {attempt + 1}/{retries + 1})",
                    extra={
                        "url": url,
                        "status_code": e.response.status_code
                    }
                )
                
            except httpx.RequestError as e:
                last_exception = e
                self._error_count += 1
                logger.warning(
                    f"Request error (attempt {attempt + 1}/{retries + 1})",
                    extra={"url": url, "error": str(e)}
                )
            
            # Exponential backoff before retry
            if attempt < retries:
                backoff = self.retry_backoff_factor * (2 ** attempt)
                await asyncio.sleep(backoff)
        
        # All retries exhausted
        if isinstance(last_exception, httpx.TimeoutException):
            raise ProGenTimeoutError(
                operation=f"HTTP {method} {url}",
                timeout_seconds=request_timeout,
                cause=last_exception
            )
        
        raise ExternalAPIError(
            message=f"Request failed after {retries + 1} attempts: {last_exception}",
            api_name=url,
            cause=last_exception
        )
    
    async def get(self, url: str, **kwargs) -> httpx.Response:
        """HTTP GET request"""
        return await self.request("GET", url, **kwargs)
    
    async def post(self, url: str, **kwargs) -> httpx.Response:
        """HTTP POST request"""
        return await self.request("POST", url, **kwargs)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get client statistics"""
        avg_time = (
            self._total_request_time / self._request_count
            if self._request_count > 0 else 0
        )
        return {
            "total_requests": self._request_count,
            "total_errors": self._error_count,
            "error_rate": self._error_count / max(self._request_count, 1),
            "average_request_time_ms": avg_time * 1000
        }
    
    async def close(self) -> None:
        """Close the HTTP client"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.info("HTTP client pool closed", extra=self.get_stats())
    
    async def health_check(self) -> bool:
        """Check if the client is healthy"""
        try:
            client = await self._ensure_client()
            return not client.is_closed
        except Exception:
            return False


# Global client pool instance
_client_pool: Optional[HTTPClientPool] = None


def get_http_client(
    max_connections: int = 100,
    max_connections_per_host: int = 20,
    **kwargs
) -> HTTPClientPool:
    """
    Get or create the global HTTP client pool.
    
    Synchronous singleton access - pool is created immediately,
    actual connections are made lazily on first request.
    """
    global _client_pool
    
    if _client_pool is None:
        _client_pool = HTTPClientPool(
            max_connections=max_connections,
            max_connections_per_host=max_connections_per_host,
            **kwargs
        )
    
    return _client_pool


async def close_http_client() -> None:
    """Close the global HTTP client pool"""
    global _client_pool
    
    if _client_pool:
        await _client_pool.close()
        _client_pool = None


@asynccontextmanager
async def http_client_context(**kwargs):
    """
    Context manager for HTTP client lifecycle.
    
    Usage:
        async with http_client_context() as client:
            response = await client.get("https://api.example.com")
    """
    client = await get_http_client(**kwargs)
    try:
        yield client
    finally:
        # Don't close - it's a shared singleton
        pass
