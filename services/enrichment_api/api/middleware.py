"""
ProGen Healthcare AI - API Middleware

Implements cross-cutting concerns:
- Correlation ID tracking
- Request/Response logging
- Error handling
- Metrics collection
"""

from typing import Callable, Optional
import time
import uuid

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from core.logging import get_logger, correlation_context
from core.exceptions import (
    ProGenException,
    ValidationError,
    RateLimitError,
    ExternalServiceError,
)

logger = get_logger(__name__)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """
    Adds correlation ID to all requests for distributed tracing.
    
    - Extracts from X-Correlation-ID header if present
    - Generates new UUID if not provided
    - Includes in response headers
    """
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable
    ) -> Response:
        # Get or generate correlation ID
        correlation_id = request.headers.get("X-Correlation-ID")
        if not correlation_id:
            correlation_id = str(uuid.uuid4())
        
        # Store in request state
        request.state.correlation_id = correlation_id
        
        # Execute request with correlation context
        with correlation_context(request_id=correlation_id):
            response = await call_next(request)
        
        # Add to response headers
        response.headers["X-Correlation-ID"] = correlation_id
        
        return response


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Logs all incoming requests and responses.
    
    Captures:
    - Method and path
    - Status code
    - Response time
    - Client info
    """
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable
    ) -> Response:
        start_time = time.time()
        
        # Log request
        logger.info(
            f"Request started: {request.method} {request.url.path}",
            extra={
                "method": request.method,
                "path": request.url.path,
                "query": str(request.query_params),
                "client_ip": request.client.host if request.client else None,
                "user_agent": request.headers.get("User-Agent")
            }
        )
        
        # Process request
        response = await call_next(request)
        
        # Calculate duration
        duration_ms = (time.time() - start_time) * 1000
        
        # Log response
        logger.info(
            f"Request completed: {request.method} {request.url.path} - {response.status_code}",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round(duration_ms, 2)
            }
        )
        
        # Add timing header
        response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
        
        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """
    Global error handling middleware.
    
    Converts exceptions to appropriate HTTP responses:
    - ProGenException -> Structured error response
    - Unhandled exceptions -> 500 Internal Server Error
    """
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable
    ) -> Response:
        try:
            return await call_next(request)
            
        except ValidationError as e:
            return self._create_error_response(
                status_code=400,
                error_type="validation_error",
                message=str(e),
                details={"field": e.field, "value": e.value}
            )
        
        except RateLimitError as e:
            response = self._create_error_response(
                status_code=429,
                error_type="rate_limit_exceeded",
                message=str(e),
                details={
                    "retry_after": e.retry_after,
                    "limit": e.limit,
                    "remaining": e.remaining
                }
            )
            response.headers["Retry-After"] = str(e.retry_after)
            return response
        
        except ExternalServiceError as e:
            return self._create_error_response(
                status_code=502,
                error_type="external_service_error",
                message=str(e),
                details={
                    "service": e.service_name,
                    "status_code": e.status_code
                }
            )
        
        except ProGenException as e:
            return self._create_error_response(
                status_code=500,
                error_type=e.error_code,
                message=str(e)
            )
        
        except Exception as e:
            logger.exception(f"Unhandled exception: {e}")
            return self._create_error_response(
                status_code=500,
                error_type="internal_server_error",
                message="An unexpected error occurred"
            )
    
    def _create_error_response(
        self,
        status_code: int,
        error_type: str,
        message: str,
        details: Optional[dict] = None
    ) -> JSONResponse:
        """Create standardized error response"""
        content = {
            "error": {
                "type": error_type,
                "message": message,
                "timestamp": time.time()
            }
        }
        
        if details:
            content["error"]["details"] = details
        
        return JSONResponse(
            status_code=status_code,
            content=content
        )


class MetricsMiddleware(BaseHTTPMiddleware):
    """
    Collects request metrics for monitoring.
    
    Tracks:
    - Request counts by endpoint
    - Response times
    - Status code distribution
    - Error rates
    """
    
    def __init__(self, app):
        super().__init__(app)
        self._request_count = 0
        self._error_count = 0
        self._total_response_time = 0.0
        self._endpoint_stats = {}
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable
    ) -> Response:
        start_time = time.time()
        
        self._request_count += 1
        
        response = await call_next(request)
        
        duration = time.time() - start_time
        self._total_response_time += duration
        
        # Track per-endpoint stats
        endpoint = f"{request.method} {request.url.path}"
        if endpoint not in self._endpoint_stats:
            self._endpoint_stats[endpoint] = {
                "count": 0,
                "errors": 0,
                "total_time": 0.0
            }
        
        self._endpoint_stats[endpoint]["count"] += 1
        self._endpoint_stats[endpoint]["total_time"] += duration
        
        if response.status_code >= 400:
            self._error_count += 1
            self._endpoint_stats[endpoint]["errors"] += 1
        
        return response
    
    def get_metrics(self) -> dict:
        """Get collected metrics"""
        avg_response_time = (
            self._total_response_time / self._request_count 
            if self._request_count > 0 else 0
        )
        
        error_rate = (
            self._error_count / self._request_count
            if self._request_count > 0 else 0
        )
        
        return {
            "total_requests": self._request_count,
            "total_errors": self._error_count,
            "error_rate": round(error_rate, 4),
            "average_response_time_ms": round(avg_response_time * 1000, 2),
            "endpoints": self._endpoint_stats
        }
