"""
ProGen Healthcare AI - API Layer

Contains:
- FastAPI routers
- Request/Response models
- Middleware
- Dependency injection
"""

from .routers import enrichment_router, health_router, v1_router
from .middleware import (
    CorrelationIdMiddleware,
    RequestLoggingMiddleware,
    ErrorHandlingMiddleware,
)
from .dependencies import (
    get_enrichment_orchestrator,
    get_gemini_service,
    get_census_service,
)

__all__ = [
    # Routers
    "enrichment_router",
    "health_router",
    "v1_router",
    # Middleware
    "CorrelationIdMiddleware",
    "RequestLoggingMiddleware", 
    "ErrorHandlingMiddleware",
    # Dependencies
    "get_enrichment_orchestrator",
    "get_gemini_service",
    "get_census_service",
]
