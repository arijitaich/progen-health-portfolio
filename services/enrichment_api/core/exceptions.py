"""
ProGen Healthcare AI - Custom Exception Hierarchy

Implements a comprehensive exception hierarchy for:
- Proper error categorization
- Clean error handling
- Consistent error responses
- Debugging and monitoring support
"""

from typing import Optional, Dict, Any
from enum import Enum


class ErrorCode(str, Enum):
    """Standardized error codes for API responses"""
    # General errors (1xxx)
    UNKNOWN_ERROR = "E1000"
    CONFIGURATION_ERROR = "E1001"
    VALIDATION_ERROR = "E1002"
    
    # External API errors (2xxx)
    EXTERNAL_API_ERROR = "E2000"
    CENSUS_API_ERROR = "E2001"
    GEMINI_API_ERROR = "E2002"
    FCC_API_ERROR = "E2003"
    GEOCODING_ERROR = "E2004"
    
    # Rate limiting and circuit breaker (3xxx)
    RATE_LIMIT_ERROR = "E3000"
    CIRCUIT_BREAKER_OPEN = "E3001"
    TIMEOUT_ERROR = "E3002"
    
    # Data errors (4xxx)
    DATA_NOT_FOUND = "E4000"
    INVALID_ZIP_CODE = "E4001"
    CACHE_ERROR = "E4002"
    PARSING_ERROR = "E4003"
    
    # Service errors (5xxx)
    SERVICE_UNAVAILABLE = "E5000"
    DEPENDENCY_ERROR = "E5001"


class ProGenException(Exception):
    """
    Base exception for all ProGen application errors.
    
    Provides structured error information for logging and API responses.
    """
    
    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.UNKNOWN_ERROR,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
        retry_after: Optional[int] = None
    ):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        self.cause = cause
        self.retry_after = retry_after
        super().__init__(self.message)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert exception to dictionary for API response"""
        result = {
            "error": True,
            "error_code": self.error_code.value,
            "message": self.message,
        }
        if self.details:
            result["details"] = self.details
        if self.retry_after:
            result["retry_after"] = self.retry_after
        return result
    
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(code={self.error_code.value}, message={self.message})"


class ConfigurationError(ProGenException):
    """Raised when there's a configuration problem"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code=ErrorCode.CONFIGURATION_ERROR,
            details=details
        )


class ValidationError(ProGenException):
    """Raised when input validation fails"""
    
    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        details = details or {}
        if field:
            details["field"] = field
        super().__init__(
            message=message,
            error_code=ErrorCode.VALIDATION_ERROR,
            details=details
        )


class ExternalAPIError(ProGenException):
    """Base class for external API errors"""
    
    def __init__(
        self,
        message: str,
        api_name: str,
        error_code: ErrorCode = ErrorCode.EXTERNAL_API_ERROR,
        status_code: Optional[int] = None,
        response_body: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        details = {"api_name": api_name}
        if status_code:
            details["status_code"] = status_code
        if response_body:
            details["response_body"] = response_body[:500]  # Truncate for safety
        
        super().__init__(
            message=message,
            error_code=error_code,
            details=details,
            cause=cause
        )


class CensusAPIError(ExternalAPIError):
    """Raised when Census API fails"""
    
    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response_body: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        super().__init__(
            message=message,
            api_name="Census API",
            error_code=ErrorCode.CENSUS_API_ERROR,
            status_code=status_code,
            response_body=response_body,
            cause=cause
        )


class GeminiAPIError(ExternalAPIError):
    """Raised when Gemini API fails"""
    
    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response_body: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        super().__init__(
            message=message,
            api_name="Gemini API",
            error_code=ErrorCode.GEMINI_API_ERROR,
            status_code=status_code,
            response_body=response_body,
            cause=cause
        )


class GeocodingError(ExternalAPIError):
    """Raised when geocoding/location lookup fails"""
    
    def __init__(
        self,
        message: str,
        zip_code: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        details = {}
        if zip_code:
            details["zip_code"] = zip_code
        super().__init__(
            message=message,
            api_name="Geocoding Service",
            error_code=ErrorCode.GEOCODING_ERROR,
            cause=cause
        )
        self.details.update(details)


class RateLimitError(ProGenException):
    """Raised when rate limit is exceeded"""
    
    def __init__(
        self,
        message: str = "Rate limit exceeded",
        retry_after: int = 60,
        limit: Optional[int] = None,
        remaining: Optional[int] = None
    ):
        details = {}
        if limit is not None:
            details["limit"] = limit
        if remaining is not None:
            details["remaining"] = remaining
        
        super().__init__(
            message=message,
            error_code=ErrorCode.RATE_LIMIT_ERROR,
            details=details,
            retry_after=retry_after
        )


class CircuitBreakerOpenError(ProGenException):
    """Raised when circuit breaker is open"""
    
    def __init__(
        self,
        service_name: str,
        retry_after: int = 30,
        failure_count: Optional[int] = None
    ):
        details = {"service_name": service_name}
        if failure_count is not None:
            details["failure_count"] = failure_count
        
        super().__init__(
            message=f"Circuit breaker open for {service_name}. Service temporarily unavailable.",
            error_code=ErrorCode.CIRCUIT_BREAKER_OPEN,
            details=details,
            retry_after=retry_after
        )


class TimeoutError(ProGenException):
    """Raised when an operation times out"""
    
    def __init__(
        self,
        operation: str,
        timeout_seconds: float,
        cause: Optional[Exception] = None
    ):
        super().__init__(
            message=f"Operation '{operation}' timed out after {timeout_seconds}s",
            error_code=ErrorCode.TIMEOUT_ERROR,
            details={"operation": operation, "timeout_seconds": timeout_seconds},
            cause=cause
        )


class DataNotFoundError(ProGenException):
    """Raised when requested data is not found"""
    
    def __init__(
        self,
        resource_type: str,
        identifier: str,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=f"{resource_type} not found: {identifier}",
            error_code=ErrorCode.DATA_NOT_FOUND,
            details={"resource_type": resource_type, "identifier": identifier, **(details or {})}
        )


class InvalidZipCodeError(ValidationError):
    """Raised when ZIP code is invalid"""
    
    def __init__(self, zip_code: str, reason: Optional[str] = None):
        message = f"Invalid ZIP code: {zip_code}"
        if reason:
            message += f" - {reason}"
        super().__init__(
            message=message,
            field="zip_code",
            details={"zip_code": zip_code, "reason": reason}
        )
        self.error_code = ErrorCode.INVALID_ZIP_CODE


class CacheError(ProGenException):
    """Raised when cache operations fail"""
    
    def __init__(
        self,
        operation: str,
        key: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        super().__init__(
            message=f"Cache {operation} failed",
            error_code=ErrorCode.CACHE_ERROR,
            details={"operation": operation, "key": key},
            cause=cause
        )


class ParsingError(ProGenException):
    """Raised when parsing fails"""
    
    def __init__(
        self,
        message: str,
        content_type: str = "JSON",
        raw_content: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        details = {"content_type": content_type}
        if raw_content:
            details["raw_content_preview"] = raw_content[:200]
        
        super().__init__(
            message=message,
            error_code=ErrorCode.PARSING_ERROR,
            details=details,
            cause=cause
        )


class ServiceUnavailableError(ProGenException):
    """Raised when a service is unavailable"""
    
    def __init__(
        self,
        service_name: str,
        retry_after: Optional[int] = 60,
        cause: Optional[Exception] = None
    ):
        super().__init__(
            message=f"Service '{service_name}' is currently unavailable",
            error_code=ErrorCode.SERVICE_UNAVAILABLE,
            details={"service_name": service_name},
            cause=cause,
            retry_after=retry_after
        )


class ExternalServiceError(ProGenException):
    """Raised when an external service operation fails"""
    
    def __init__(
        self,
        service_name: str,
        operation: str,
        message: Optional[str] = None,
        status_code: Optional[int] = None,
        cause: Optional[Exception] = None
    ):
        error_message = message or f"External service '{service_name}' failed during '{operation}'"
        details = {
            "service_name": service_name,
            "operation": operation
        }
        if status_code:
            details["status_code"] = status_code
        
        super().__init__(
            message=error_message,
            error_code=ErrorCode.EXTERNAL_API_ERROR,
            details=details,
            cause=cause
        )


class ServiceError(ProGenException):
    """Generic service error for internal service failures"""
    
    def __init__(
        self,
        service_name: str,
        message: str,
        operation: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        details = {"service_name": service_name}
        if operation:
            details["operation"] = operation
        
        super().__init__(
            message=message,
            error_code=ErrorCode.INTERNAL_ERROR,
            details=details,
            cause=cause
        )
