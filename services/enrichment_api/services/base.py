"""
ProGen Healthcare AI - Base Service

Provides base classes and protocols for all services.
Implements common patterns: logging, error handling, metrics.
"""

from abc import ABC, abstractmethod
from typing import TypeVar, Generic, Optional, Any, Dict
from datetime import datetime
import asyncio

from core.logging import get_logger, correlation_context
from core.exceptions import ServiceError
from infrastructure.circuit_breaker import CircuitBreaker, circuit_breaker_registry

T = TypeVar('T')
R = TypeVar('R')


class ServiceProtocol(ABC):
    """
    Protocol defining the interface for all services.
    
    All services must implement health_check and get_metrics.
    """
    
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check service health"""
        pass
    
    @abstractmethod
    def get_metrics(self) -> Dict[str, Any]:
        """Get service metrics"""
        pass


class BaseService(ServiceProtocol):
    """
    Base class for all services.
    
    Provides:
    - Structured logging
    - Error handling
    - Metrics collection
    - Circuit breaker integration
    - Correlation ID propagation
    """
    
    def __init__(
        self,
        service_name: str,
        circuit_breaker: Optional[CircuitBreaker] = None
    ):
        self.service_name = service_name
        self.logger = get_logger(f"service.{service_name}")
        self._circuit_breaker = circuit_breaker
        
        # Metrics
        self._total_requests = 0
        self._successful_requests = 0
        self._failed_requests = 0
        self._total_latency_ms = 0.0
        self._started_at = datetime.utcnow()
    
    @property
    def circuit_breaker(self) -> Optional[CircuitBreaker]:
        """Get or create circuit breaker for this service"""
        if self._circuit_breaker is None:
            self._circuit_breaker = circuit_breaker_registry.get_or_create(
                f"{self.service_name}_circuit"
            )
        return self._circuit_breaker
    
    async def execute_with_circuit_breaker(
        self,
        func,
        *args,
        fallback=None,
        **kwargs
    ) -> Any:
        """
        Execute a function with circuit breaker protection.
        
        Args:
            func: Async function to execute
            *args: Positional arguments
            fallback: Fallback value if circuit is open or call fails
            **kwargs: Keyword arguments
        
        Returns:
            Result of function or fallback value
        """
        cb = self.circuit_breaker
        if cb:
            return await cb.call(func, *args, fallback=fallback, **kwargs)
        return await func(*args, **kwargs)
    
    def _record_request(
        self,
        success: bool,
        latency_ms: float,
        operation: str = "unknown"
    ) -> None:
        """Record request metrics"""
        self._total_requests += 1
        self._total_latency_ms += latency_ms
        
        if success:
            self._successful_requests += 1
        else:
            self._failed_requests += 1
        
        self.logger.debug(
            f"Request completed: {operation}",
            extra={
                "success": success,
                "latency_ms": latency_ms,
                "operation": operation
            }
        )
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Default health check implementation.
        
        Override in subclasses for service-specific health checks.
        """
        cb_healthy = True
        if self._circuit_breaker:
            cb_healthy = self._circuit_breaker.state.value != "open"
        
        return {
            "service": self.service_name,
            "healthy": cb_healthy,
            "circuit_breaker_state": (
                self._circuit_breaker.state.value 
                if self._circuit_breaker else "none"
            ),
            "uptime_seconds": (
                datetime.utcnow() - self._started_at
            ).total_seconds()
        }
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get service metrics"""
        avg_latency = (
            self._total_latency_ms / self._total_requests 
            if self._total_requests > 0 else 0
        )
        
        success_rate = (
            self._successful_requests / self._total_requests
            if self._total_requests > 0 else 1.0
        )
        
        return {
            "service": self.service_name,
            "total_requests": self._total_requests,
            "successful_requests": self._successful_requests,
            "failed_requests": self._failed_requests,
            "success_rate": round(success_rate, 4),
            "average_latency_ms": round(avg_latency, 2),
            "uptime_seconds": (
                datetime.utcnow() - self._started_at
            ).total_seconds(),
            "circuit_breaker_stats": (
                self._circuit_breaker.get_stats()
                if self._circuit_breaker else None
            )
        }
    
    def reset_metrics(self) -> None:
        """Reset metrics counters"""
        self._total_requests = 0
        self._successful_requests = 0
        self._failed_requests = 0
        self._total_latency_ms = 0.0


class AsyncContextManager:
    """
    Async context manager for timed operations.
    
    Usage:
        async with AsyncContextManager(service, "operation_name") as ctx:
            result = await do_something()
            ctx.set_result(result)
    """
    
    def __init__(self, service: BaseService, operation: str):
        self.service = service
        self.operation = operation
        self._start_time: Optional[float] = None
        self._success = True
        self._result: Any = None
    
    async def __aenter__(self):
        self._start_time = asyncio.get_event_loop().time()
        self.service.logger.debug(f"Starting operation: {self.operation}")
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        elapsed = (asyncio.get_event_loop().time() - self._start_time) * 1000
        self._success = exc_type is None
        
        self.service._record_request(
            success=self._success,
            latency_ms=elapsed,
            operation=self.operation
        )
        
        if not self._success:
            self.service.logger.error(
                f"Operation failed: {self.operation}",
                extra={"error": str(exc_val)},
                exc_info=True
            )
        
        return False  # Don't suppress exceptions
    
    def set_result(self, result: Any) -> None:
        """Store operation result"""
        self._result = result


class RetryableService(BaseService):
    """
    Service with built-in retry logic.
    
    Extends BaseService with exponential backoff retry capabilities.
    """
    
    def __init__(
        self,
        service_name: str,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        **kwargs
    ):
        super().__init__(service_name, **kwargs)
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
    
    async def retry_with_backoff(
        self,
        func,
        *args,
        retryable_exceptions: tuple = (Exception,),
        **kwargs
    ) -> Any:
        """
        Execute function with exponential backoff retry.
        
        Args:
            func: Async function to execute
            *args: Positional arguments
            retryable_exceptions: Tuple of exceptions that trigger retry
            **kwargs: Keyword arguments
        
        Returns:
            Function result
        
        Raises:
            Last exception if all retries fail
        """
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return await func(*args, **kwargs)
            except retryable_exceptions as e:
                last_exception = e
                
                if attempt < self.max_retries:
                    delay = min(
                        self.base_delay * (2 ** attempt),
                        self.max_delay
                    )
                    self.logger.warning(
                        f"Retry attempt {attempt + 1}/{self.max_retries}",
                        extra={
                            "delay": delay,
                            "error": str(e),
                            "operation": func.__name__
                        }
                    )
                    await asyncio.sleep(delay)
        
        raise last_exception
