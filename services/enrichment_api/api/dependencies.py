"""
ProGen Healthcare AI - API Dependencies

Implements dependency injection for FastAPI.
Provides singleton service instances with proper lifecycle management.
"""

from typing import Optional, AsyncGenerator
from functools import lru_cache

from fastapi import Depends, Request

from services.orchestrator import EnrichmentOrchestrator
from services.gemini_intelligence import GeminiIntelligenceService
from services.census_service import CensusService
from core.config import get_settings, Settings
from core.logging import get_logger

logger = get_logger(__name__)


# =============================================================================
# SINGLETON SERVICE INSTANCES
# =============================================================================

_gemini_service: Optional[GeminiIntelligenceService] = None
_census_service: Optional[CensusService] = None
_enrichment_orchestrator: Optional[EnrichmentOrchestrator] = None


def get_gemini_service() -> GeminiIntelligenceService:
    """
    Get singleton Gemini Intelligence Service.
    
    Implements lazy initialization for efficient resource usage.
    """
    global _gemini_service
    
    if _gemini_service is None:
        logger.info("Initializing GeminiIntelligenceService")
        _gemini_service = GeminiIntelligenceService()
    
    return _gemini_service


def get_census_service() -> CensusService:
    """
    Get singleton Census Service.
    
    Implements lazy initialization for efficient resource usage.
    """
    global _census_service
    
    if _census_service is None:
        logger.info("Initializing CensusService")
        _census_service = CensusService()
    
    return _census_service


def get_enrichment_orchestrator() -> EnrichmentOrchestrator:
    """
    Get singleton Enrichment Orchestrator with injected dependencies.
    
    Directly initializes sub-services to avoid FastAPI Depends issues
    with singleton pattern.
    """
    global _enrichment_orchestrator
    
    if _enrichment_orchestrator is None:
        logger.info("Initializing EnrichmentOrchestrator")
        # Get actual service instances (not Depends objects)
        gemini_svc = get_gemini_service()
        census_svc = get_census_service()
        
        _enrichment_orchestrator = EnrichmentOrchestrator(
            gemini_service=gemini_svc,
            census_service=census_svc
        )
    
    return _enrichment_orchestrator


# =============================================================================
# REQUEST CONTEXT DEPENDENCIES
# =============================================================================

def get_client_id(request: Request) -> Optional[str]:
    """
    Extract client ID from request for rate limiting.
    
    Checks:
    1. X-Client-ID header
    2. API key from Authorization header
    3. IP address as fallback
    """
    # Check custom header
    client_id = request.headers.get("X-Client-ID")
    if client_id:
        return client_id
    
    # Check API key
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:20]  # First 13 chars of token
    
    # Fallback to client IP
    if request.client:
        return request.client.host
    
    return None


def get_correlation_id(request: Request) -> str:
    """
    Get or generate correlation ID for request tracing.
    """
    correlation_id = request.headers.get("X-Correlation-ID")
    if not correlation_id:
        import uuid
        correlation_id = str(uuid.uuid4())
    return correlation_id


# =============================================================================
# SETTINGS DEPENDENCY
# =============================================================================

@lru_cache()
def get_cached_settings() -> Settings:
    """
    Get cached settings instance.
    
    Uses lru_cache for performance.
    """
    return get_settings()


# =============================================================================
# LIFECYCLE MANAGEMENT
# =============================================================================

async def startup_services() -> None:
    """
    Initialize all services on application startup.
    
    Called by FastAPI's lifespan event.
    """
    logger.info("Starting up services...")
    
    # Pre-initialize services
    get_gemini_service()
    get_census_service()
    get_enrichment_orchestrator()
    
    logger.info("All services initialized")


async def shutdown_services() -> None:
    """
    Cleanup services on application shutdown.
    
    Called by FastAPI's lifespan event.
    """
    global _gemini_service, _census_service, _enrichment_orchestrator
    
    logger.info("Shutting down services...")
    
    # Clear singleton instances
    _gemini_service = None
    _census_service = None
    _enrichment_orchestrator = None
    
    logger.info("Services shutdown complete")
