"""
ProGen Healthcare AI - API Routers

FastAPI routers for enrichment and health endpoints.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime

from fastapi import APIRouter, Depends, Query, HTTPException, Request
from pydantic import BaseModel, Field

from .dependencies import (
    get_enrichment_orchestrator,
    get_gemini_service,
    get_census_service,
    get_client_id,
    get_correlation_id,
)
from services.orchestrator import EnrichmentOrchestrator
from services.gemini_intelligence import GeminiIntelligenceService
from services.census_service import CensusService
from domain.models import PatientContext, EnrichmentResult
from domain.enums import InsuranceType
from core.logging import get_logger

logger = get_logger(__name__)


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class EnrichmentRequest(BaseModel):
    """Request model for patient enrichment"""
    zip_code: str = Field(..., min_length=5, description="Patient ZIP code")
    age: Optional[int] = Field(None, ge=0, le=150, description="Patient age")
    gender: Optional[str] = Field(None, description="Patient gender")
    medications: List[str] = Field(default_factory=list, description="Current medications")
    conditions: List[str] = Field(default_factory=list, description="Chronic conditions")
    icd10_codes: List[str] = Field(default_factory=list, description="ICD-10 diagnosis codes")
    insurance_type: Optional[str] = Field(None, description="Insurance type")
    include_live_intelligence: bool = Field(True, description="Include Gemini web search")
    include_census: bool = Field(True, description="Include Census data")
    
    class Config:
        json_schema_extra = {
            "example": {
                "zip_code": "90210",
                "age": 65,
                "medications": ["Metformin", "Lisinopril"],
                "conditions": ["diabetes", "hypertension"],
                "include_live_intelligence": True,
                "include_census": True
            }
        }


class QuickEnrichmentRequest(BaseModel):
    """Simplified request for quick enrichment"""
    zip_code: str = Field(..., min_length=5)
    medications: List[str] = Field(default_factory=list)
    conditions: List[str] = Field(default_factory=list)


class LiveIntelligenceRequest(BaseModel):
    """Request for live intelligence only"""
    zip_code: str = Field(..., min_length=5)
    medications: List[str] = Field(default_factory=list)
    conditions: List[str] = Field(default_factory=list)
    insurance_type: Optional[str] = None


class EnrichmentResponse(BaseModel):
    """Response model for enrichment results"""
    request_id: str
    status: str
    processing_time_ms: Optional[int]
    data: Dict[str, Any]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Response model for health check"""
    status: str
    timestamp: datetime
    version: str
    services: Dict[str, Any]


# =============================================================================
# ENRICHMENT ROUTER
# =============================================================================

enrichment_router = APIRouter(prefix="/api/v2", tags=["Enrichment"])


@enrichment_router.post(
    "/enrich",
    response_model=EnrichmentResponse,
    summary="Full Patient Enrichment",
    description="Perform comprehensive patient data enrichment with Census and live intelligence"
)
async def enrich_patient(
    request: EnrichmentRequest,
    orchestrator: EnrichmentOrchestrator = Depends(get_enrichment_orchestrator),
    client_id: Optional[str] = Depends(get_client_id),
    correlation_id: str = Depends(get_correlation_id)
) -> EnrichmentResponse:
    """
    Enrich patient data with demographic and real-time intelligence.
    
    Returns comprehensive enrichment including:
    - Census demographic data
    - Health insurance estimates
    - Income/poverty data
    - Live intelligence (drug alerts, outbreaks, environmental, assistance)
    """
    logger.info(
        f"Enrichment request received",
        extra={
            "zip_code": request.zip_code,
            "correlation_id": correlation_id
        }
    )
    
    # Convert to PatientContext
    insurance = None
    if request.insurance_type:
        try:
            insurance = InsuranceType(request.insurance_type.lower())
        except ValueError:
            insurance = InsuranceType.UNKNOWN
    
    context = PatientContext(
        zip_code=request.zip_code,
        age=request.age,
        gender=request.gender,
        medications=request.medications,
        conditions=request.conditions,
        icd10_codes=request.icd10_codes,
        insurance_type=insurance,
        request_id=correlation_id
    )
    
    # Perform enrichment
    result = await orchestrator.enrich_patient_data(
        patient_context=context,
        include_live_intelligence=request.include_live_intelligence,
        include_census=request.include_census,
        client_id=client_id
    )
    
    return _format_response(result)


@enrichment_router.post(
    "/enrich/quick",
    response_model=EnrichmentResponse,
    summary="Quick Enrichment",
    description="Simplified enrichment with minimal input"
)
async def quick_enrich(
    request: QuickEnrichmentRequest,
    orchestrator: EnrichmentOrchestrator = Depends(get_enrichment_orchestrator),
    client_id: Optional[str] = Depends(get_client_id)
) -> EnrichmentResponse:
    """Quick enrichment with minimal required fields"""
    result = await orchestrator.get_quick_enrichment(
        zip_code=request.zip_code,
        medications=request.medications,
        conditions=request.conditions
    )
    
    return _format_response(result)


@enrichment_router.post(
    "/live-intelligence",
    summary="Live Intelligence Only",
    description="Get real-time web search intelligence without Census data"
)
async def get_live_intelligence(
    request: LiveIntelligenceRequest,
    gemini_service: GeminiIntelligenceService = Depends(get_gemini_service),
    client_id: Optional[str] = Depends(get_client_id)
) -> Dict[str, Any]:
    """
    Get live intelligence from Gemini web search.
    
    Returns 4 categories:
    - Drug Supply Risk
    - Outbreak Risk
    - Environmental Risk
    - Assistance Programs
    """
    context = PatientContext(
        zip_code=request.zip_code,
        medications=request.medications,
        conditions=request.conditions
    )
    
    result = await gemini_service.get_live_intelligence(context)
    
    return {
        "status": "success",
        "data": {
            "drug_supply_risk": (
                result.drug_supply_risk.model_dump() 
                if result.drug_supply_risk else None
            ),
            "outbreak_risk": (
                result.outbreak_risk.model_dump()
                if result.outbreak_risk else None
            ),
            "environmental_risk": (
                result.environmental_risk.model_dump()
                if result.environmental_risk else None
            ),
            "assistance_programs": (
                result.assistance_programs.model_dump()
                if result.assistance_programs else None
            ),
            "overall_risk_level": result.overall_risk_level.value,
            "processing_time_ms": result.processing_time_ms
        }
    }


@enrichment_router.get(
    "/census/{zip_code}",
    summary="Census Data Only",
    description="Get Census demographic data for a ZIP code"
)
async def get_census_data(
    zip_code: str,
    census_service: CensusService = Depends(get_census_service)
) -> Dict[str, Any]:
    """Get Census data for a ZIP code"""
    
    # Get location
    state_fips, county_fips, county_name = await census_service.get_location_from_zip(zip_code)
    
    # Get all Census data
    acs_data = await census_service.get_acs_data(state_fips, county_fips, zip_code)
    sahie_data = await census_service.get_sahie_data(state_fips, county_fips, zip_code)
    saipe_data = await census_service.get_saipe_data(state_fips, county_fips, zip_code)
    cre_data = await census_service.get_cre_data(state_fips, county_fips)
    zbp_data = await census_service.get_zbp_data(zip_code)
    
    return {
        "status": "success",
        "zip_code": zip_code,
        "county": county_name,
        "state_fips": state_fips,
        "county_fips": county_fips,
        "data": {
            "demographics": acs_data.model_dump() if acs_data else None,
            "health_insurance": sahie_data.model_dump() if sahie_data else None,
            "income_poverty": saipe_data.model_dump() if saipe_data else None,
            "community_resilience": cre_data,
            "business_patterns": zbp_data
        }
    }


# =============================================================================
# HEALTH ROUTER
# =============================================================================

health_router = APIRouter(tags=["Health"])


@health_router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health Check",
    description="Check API and service health"
)
async def health_check(
    orchestrator: EnrichmentOrchestrator = Depends(get_enrichment_orchestrator)
) -> HealthResponse:
    """
    Get health status of API and all services.
    
    Checks:
    - Gemini service connectivity
    - Census API connectivity
    - Circuit breaker states
    """
    health = await orchestrator.health_check()
    
    return HealthResponse(
        status="healthy" if health.get("healthy", False) else "degraded",
        timestamp=datetime.utcnow(),
        version="2.0.0",
        services=health.get("services", {})
    )


@health_router.get(
    "/metrics",
    summary="Service Metrics",
    description="Get service performance metrics"
)
async def get_metrics(
    orchestrator: EnrichmentOrchestrator = Depends(get_enrichment_orchestrator)
) -> Dict[str, Any]:
    """Get performance metrics for all services"""
    return orchestrator.get_metrics()


@health_router.get(
    "/ready",
    summary="Readiness Check",
    description="Check if service is ready to accept requests"
)
async def readiness_check(
    orchestrator: EnrichmentOrchestrator = Depends(get_enrichment_orchestrator)
) -> Dict[str, Any]:
    """Simple readiness probe for Kubernetes"""
    return {"ready": True, "timestamp": datetime.utcnow().isoformat()}


@health_router.get(
    "/live",
    summary="Liveness Check",
    description="Simple liveness probe"
)
async def liveness_check() -> Dict[str, Any]:
    """Simple liveness probe for Kubernetes"""
    return {"alive": True, "timestamp": datetime.utcnow().isoformat()}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def _format_response(result: EnrichmentResult) -> EnrichmentResponse:
    """Format EnrichmentResult into API response"""
    
    # Convert to serializable dict
    data = {
        "patient_context": {
            "zip_code": result.patient_context.zip_code,
            "age": result.patient_context.age,
            "medications": result.patient_context.medications,
            "conditions": result.patient_context.conditions
        },
        "census_data": (
            result.census_data.model_dump() 
            if result.census_data else None
        ),
        "health_insurance_data": (
            result.health_insurance_data.model_dump()
            if result.health_insurance_data else None
        ),
        "income_poverty_data": (
            result.income_poverty_data.model_dump()
            if result.income_poverty_data else None
        ),
        "live_intelligence": None,
        "risk_assessment": {
            "overall_score": result.overall_risk_score,
            "risk_factors": result.risk_factors
        },
        "data_sources": {
            "successful": [s.value for s in result.data_sources_successful],
            "failed": [s.value for s in result.data_sources_failed]
        }
    }
    
    # Format live intelligence if present
    if result.live_intelligence:
        li = result.live_intelligence
        data["live_intelligence"] = {
            "drug_supply_risk": (
                li.drug_supply_risk.model_dump()
                if li.drug_supply_risk else None
            ),
            "outbreak_risk": (
                li.outbreak_risk.model_dump()
                if li.outbreak_risk else None
            ),
            "environmental_risk": (
                li.environmental_risk.model_dump()
                if li.environmental_risk else None
            ),
            "assistance_programs": (
                li.assistance_programs.model_dump()
                if li.assistance_programs else None
            ),
            "overall_risk_level": li.overall_risk_level.value,
            "processing_time_ms": li.processing_time_ms
        }
    
    return EnrichmentResponse(
        request_id=result.request_id,
        status=result.status.value,
        processing_time_ms=result.processing_time_ms,
        data=data,
        errors=result.errors,
        warnings=result.warnings
    )


# =============================================================================
# V1 ROUTER (Backward Compatibility with insurer-platform)
# =============================================================================

v1_router = APIRouter(prefix="/api/v1", tags=["Enrichment V1"])


class ComprehensiveEnrichmentRequest(BaseModel):
    """Request model for comprehensive patient enrichment (v1 compatibility)"""
    zip_code: str = Field(..., min_length=5, description="Patient ZIP code")
    age: Optional[int] = Field(None, ge=0, le=150, description="Patient age")
    gender: Optional[str] = Field(None, description="Patient gender")
    medications: List[str] = Field(default_factory=list, description="Current medications")
    conditions: List[str] = Field(default_factory=list, description="Chronic conditions")
    icd10_codes: List[str] = Field(default_factory=list, description="ICD-10 diagnosis codes")
    insurance_type: Optional[str] = Field(None, description="Insurance type")
    
    class Config:
        json_schema_extra = {
            "example": {
                "zip_code": "90210",
                "age": 65,
                "medications": ["Metformin", "Lisinopril"],
                "conditions": ["diabetes", "hypertension"]
            }
        }


@v1_router.post(
    "/enrich-patient-comprehensive",
    summary="Comprehensive Patient Enrichment (V1)",
    description="Full patient enrichment with Census and live intelligence for insurer-platform"
)
async def enrich_patient_comprehensive_v1(
    request: ComprehensiveEnrichmentRequest,
    orchestrator: EnrichmentOrchestrator = Depends(get_enrichment_orchestrator),
    client_id: Optional[str] = Depends(get_client_id),
    correlation_id: str = Depends(get_correlation_id)
) -> Dict[str, Any]:
    """
    Comprehensive enrichment endpoint for backward compatibility.
    
    Returns data in format expected by insurer-platform backend.
    """
    logger.info(
        f"V1 Comprehensive enrichment request",
        extra={
            "zip_code": request.zip_code,
            "correlation_id": correlation_id
        }
    )
    
    # Convert to PatientContext
    insurance = None
    if request.insurance_type:
        try:
            insurance = InsuranceType(request.insurance_type.lower())
        except ValueError:
            insurance = InsuranceType.UNKNOWN
    
    context = PatientContext(
        zip_code=request.zip_code,
        age=request.age,
        gender=request.gender,
        medications=request.medications,
        conditions=request.conditions,
        icd10_codes=request.icd10_codes,
        insurance_type=insurance,
        request_id=correlation_id
    )
    
    # Perform enrichment
    result = await orchestrator.enrich_patient_data(
        patient_context=context,
        include_live_intelligence=True,
        include_census=True,
        client_id=client_id
    )
    
    # Format response for insurer-platform compatibility
    response = {
        "request_id": result.request_id,
        "status": result.status.value,
        "processing_time_ms": result.processing_time_ms,
        "census_data": {},
        "social_determinants": {},
        "insurance_analytics": {},
        "live_intelligence": {}
    }
    
    # Census data formatting
    if result.census_data:
        cd = result.census_data
        response["census_data"] = {
            "zip_code": cd.zip_code,
            "derived_metrics": {
                "poverty_rate_pct": cd.poverty_rate,
                "poverty_rate": cd.poverty_rate,
                "median_income": float(cd.median_household_income) if cd.median_household_income else None,
                "education_bachelor_plus_pct": cd.bachelors_degree_rate,
            },
            "area_statistics": {
                "total_population": cd.total_population,
                "median_household_income": float(cd.median_household_income) if cd.median_household_income else None,
                "median_age": cd.median_age,
            },
            "zbp_data": {}
        }
    
    # Health insurance data
    if result.health_insurance_data:
        hi = result.health_insurance_data
        response["insurance_analytics"] = {
            "uninsured_rate": hi.total_uninsured_rate,
            "private_coverage_rate": hi.private_coverage_rate,
            "public_coverage_rate": hi.public_coverage_rate,
            "county": hi.county,
        }
    
    # Add uninsured rate to census_data if available
    if result.health_insurance_data and result.health_insurance_data.total_uninsured_rate:
        if "area_statistics" in response["census_data"]:
            response["census_data"]["area_statistics"]["uninsured_rate"] = result.health_insurance_data.total_uninsured_rate
    
    # Social determinants
    response["social_determinants"] = {
        "risk_factors": result.risk_factors,
        "overall_risk_score": result.overall_risk_score
    }
    
    # Live intelligence formatting
    if result.live_intelligence:
        li = result.live_intelligence
        response["live_intelligence"] = {
            "drug_supply_risk": li.drug_supply_risk.model_dump() if li.drug_supply_risk else None,
            "outbreak_risk": li.outbreak_risk.model_dump() if li.outbreak_risk else None,
            "environmental_risk": li.environmental_risk.model_dump() if li.environmental_risk else None,
            "assistance_programs": li.assistance_programs.model_dump() if li.assistance_programs else None,
            "overall_risk_level": li.overall_risk_level.value if li.overall_risk_level else "unknown",
            "processing_time_ms": li.processing_time_ms
        }
    
    return response
