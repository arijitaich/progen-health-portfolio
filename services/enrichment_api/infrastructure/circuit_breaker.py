"""
ProGen Healthcare AI - Circuit Breaker Pattern Implementation

Implements:
- Circuit breaker for fault tolerance
- Three states: CLOSED, OPEN, HALF_OPEN
- Automatic recovery
- Metrics collection
- Registry for managing multiple breakers
"""

import asyncio
import time
from typing import Optional, Dict, Any, Callable, TypeVar
from enum import Enum
from dataclasses import dataclass, field
from functools import wraps
import threading

from core.logging import get_logger
from core.exceptions import CircuitBreakerOpenError

logger = get_logger(__name__)

T = TypeVar('T')


class CircuitState(str, Enum):
    """Circuit breaker states"""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker"""
    failure_threshold: int = 5          # Failures before opening
    recovery_timeout: float = 30.0      # Seconds before trying again
    half_open_max_calls: int = 3        # Max calls in half-open state
    success_threshold: int = 2          # Successes needed to close
    
    # Exceptions that trigger the circuit breaker
    # If None, all exceptions trigger it
    monitored_exceptions: tuple = (Exception,)


@dataclass
class CircuitBreakerState:
    """Current state of a circuit breaker"""
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0.0
    last_state_change: float = field(default_factory=time.time)
    half_open_calls: int = 0
    
    # Metrics
    total_calls: int = 0
    total_failures: int = 0
    total_successes: int = 0


class CircuitBreaker:
    """
    Circuit breaker implementation for fault tolerance.
    
    States:
    - CLOSED: Normal operation, requests pass through
    - OPEN: Circuit tripped, requests fail immediately
    - HALF_OPEN: Testing recovery, limited requests allowed
    
    Usage:
        breaker = CircuitBreaker("census_api")
        
        async with breaker:
            result = await external_api_call()
    """
    
    def __init__(
        self,
        name: str,
        config: Optional[CircuitBreakerConfig] = None
    ):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitBreakerState()
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> CircuitState:
        return self._state.state
    
    @property
    def is_closed(self) -> bool:
        return self._state.state == CircuitState.CLOSED
    
    @property
    def is_open(self) -> bool:
        return self._state.state == CircuitState.OPEN
    
    async def _check_state(self) -> None:
        """Check and potentially update circuit state"""
        if self._state.state == CircuitState.OPEN:
            # Check if recovery timeout has passed
            time_since_failure = time.time() - self._state.last_failure_time
            if time_since_failure >= self.config.recovery_timeout:
                await self._transition_to(CircuitState.HALF_OPEN)
    
    async def _transition_to(self, new_state: CircuitState) -> None:
        """Transition to a new state"""
        old_state = self._state.state
        self._state.state = new_state
        self._state.last_state_change = time.time()
        
        if new_state == CircuitState.HALF_OPEN:
            self._state.half_open_calls = 0
            self._state.success_count = 0
        
        logger.info(
            f"Circuit breaker '{self.name}' state change: {old_state} -> {new_state}",
            extra={
                "circuit_breaker": self.name,
                "old_state": old_state,
                "new_state": new_state,
                "failure_count": self._state.failure_count
            }
        )
    
    async def _record_success(self) -> None:
        """Record a successful call"""
        self._state.total_successes += 1
        self._state.total_calls += 1
        
        if self._state.state == CircuitState.HALF_OPEN:
            self._state.success_count += 1
            if self._state.success_count >= self.config.success_threshold:
                # Service recovered, close the circuit
                self._state.failure_count = 0
                await self._transition_to(CircuitState.CLOSED)
    
    async def _record_failure(self, exception: Exception) -> None:
        """Record a failed call"""
        self._state.total_failures += 1
        self._state.total_calls += 1
        self._state.failure_count += 1
        self._state.last_failure_time = time.time()
        
        logger.warning(
            f"Circuit breaker '{self.name}' recorded failure",
            extra={
                "circuit_breaker": self.name,
                "failure_count": self._state.failure_count,
                "exception": str(exception)
            }
        )
        
        if self._state.state == CircuitState.HALF_OPEN:
            # Failed during recovery test, reopen
            await self._transition_to(CircuitState.OPEN)
        elif self._state.failure_count >= self.config.failure_threshold:
            # Threshold exceeded, open the circuit
            await self._transition_to(CircuitState.OPEN)
    
    async def _can_execute(self) -> bool:
        """Check if a call can be executed"""
        await self._check_state()
        
        if self._state.state == CircuitState.CLOSED:
            return True
        
        if self._state.state == CircuitState.OPEN:
            return False
        
        # HALF_OPEN: allow limited calls
        if self._state.half_open_calls < self.config.half_open_max_calls:
            self._state.half_open_calls += 1
            return True
        
        return False
    
    async def __aenter__(self) -> 'CircuitBreaker':
        """Context manager entry"""
        async with self._lock:
            if not await self._can_execute():
                raise CircuitBreakerOpenError(
                    service_name=self.name,
                    retry_after=int(
                        self.config.recovery_timeout - 
                        (time.time() - self._state.last_failure_time)
                    ),
                    failure_count=self._state.failure_count
                )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        """Context manager exit"""
        async with self._lock:
            if exc_type is None:
                await self._record_success()
            elif isinstance(exc_val, self.config.monitored_exceptions):
                await self._record_failure(exc_val)
        
        # Don't suppress exceptions
        return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get circuit breaker statistics"""
        return {
            "name": self.name,
            "state": self._state.state.value,
            "failure_count": self._state.failure_count,
            "total_calls": self._state.total_calls,
            "total_failures": self._state.total_failures,
            "total_successes": self._state.total_successes,
            "failure_rate": (
                self._state.total_failures / max(self._state.total_calls, 1)
            ),
            "last_failure_time": self._state.last_failure_time,
            "last_state_change": self._state.last_state_change
        }
    
    async def reset(self) -> None:
        """Manually reset the circuit breaker"""
        async with self._lock:
            self._state = CircuitBreakerState()
            logger.info(f"Circuit breaker '{self.name}' manually reset")


class CircuitBreakerRegistry:
    """
    Registry for managing multiple circuit breakers.
    
    Singleton pattern for global access.
    """
    
    _instance: Optional['CircuitBreakerRegistry'] = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._breakers: Dict[str, CircuitBreaker] = {}
        return cls._instance
    
    def get_or_create(
        self,
        name: str,
        config: Optional[CircuitBreakerConfig] = None
    ) -> CircuitBreaker:
        """Get existing or create new circuit breaker"""
        if name not in self._breakers:
            self._breakers[name] = CircuitBreaker(name, config)
            logger.info(f"Created circuit breaker: {name}")
        return self._breakers[name]
    
    def get(self, name: str) -> Optional[CircuitBreaker]:
        """Get circuit breaker by name"""
        return self._breakers.get(name)
    
    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get stats for all circuit breakers"""
        return {
            name: breaker.get_stats()
            for name, breaker in self._breakers.items()
        }
    
    async def reset_all(self) -> None:
        """Reset all circuit breakers"""
        for breaker in self._breakers.values():
            await breaker.reset()


# Global registry
_registry = CircuitBreakerRegistry()


def get_circuit_breaker(
    name: str,
    config: Optional[CircuitBreakerConfig] = None
) -> CircuitBreaker:
    """Get or create a circuit breaker"""
    return _registry.get_or_create(name, config)


def circuit_protected(
    name: str,
    config: Optional[CircuitBreakerConfig] = None
):
    """
    Decorator to protect a function with circuit breaker.
    
    Usage:
        @circuit_protected("census_api")
        async def call_census_api():
            ...
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        breaker = get_circuit_breaker(name, config)
        
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            async with breaker:
                return await func(*args, **kwargs)
        
        return wrapper
    return decorator


# Alias for backward compatibility
circuit_breaker_registry = _registry
