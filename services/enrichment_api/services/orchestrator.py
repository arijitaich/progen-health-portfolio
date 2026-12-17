"""
ProGen Healthcare AI - Enrichment Orchestrator

Enterprise-grade service orchestration layer.
Coordinates multiple services for patient data enrichment.

Implements:
- Parallel service execution
- Graceful degradation
- Result aggregation
- Comprehensive error handling
"""

from typing import Dict, List, Optional, Any
from datetime import datetime
import asyncio
import uuid
import time

from .base import BaseService, AsyncContextManager
from .gemini_intelligence import GeminiIntelligenceService
from .census_service import CensusService
from core.config import get_settings
from core.logging import get_logger, correlation_context
from core.exceptions import ServiceError, ValidationError
from infrastructure.rate_limiter import get_rate_limiter, RateLimiterConfig
from domain.models import (
    PatientContext,
    EnrichmentResult,
    LiveIntelligenceResult,
    CensusData,
    HealthInsuranceData,
    IncomePovertyData,
)
from domain.enums import DataSource, EnrichmentStatus, RiskLevel

logger = get_logger(__name__)


class EnrichmentOrchestrator(BaseService):
    """
    Orchestrates patient data enrichment across multiple services.
    
    Coordinates:
    - Census data retrieval (ACS, SAHIE, SAIPE, CRE, ZBP)
    - Live intelligence (Gemini web search)
    - Risk calculation
    
    Features:
    - Parallel execution for performance
    - Graceful degradation on partial failures
    - Comprehensive logging and metrics
    - Rate limiting for external APIs
    """
    
    def __init__(
        self,
        gemini_service: Optional[GeminiIntelligenceService] = None,
        census_service: Optional[CensusService] = None
    ):
        super().__init__(service_name="enrichment_orchestrator")
        
        # Initialize services (with dependency injection support)
        self._gemini_service = gemini_service or GeminiIntelligenceService()
        self._census_service = census_service or CensusService()
        
        # Configure rate limiter
        rate_limiter = get_rate_limiter()
        rate_limiter.configure(RateLimiterConfig(
            requests_per_minute=60,
            burst_size=10,
            per_client_rpm=20
        ))
    
    async def enrich_patient_data(
        self,
        patient_context: PatientContext,
        include_live_intelligence: bool = True,
        include_census: bool = True,
        client_id: Optional[str] = None
    ) -> EnrichmentResult:
        """
        Perform comprehensive patient data enrichment.
        
        Args:
            patient_context: Patient information for enrichment
            include_live_intelligence: Whether to fetch Gemini intelligence
            include_census: Whether to fetch Census data
            client_id: Optional client identifier for rate limiting
        
        Returns:
            EnrichmentResult with all enriched data
        """
        request_id = str(uuid.uuid4())
        start_time = time.time()
        
        # Create result object
        result = EnrichmentResult(
            request_id=request_id,
            patient_context=patient_context,
            status=EnrichmentStatus.PROCESSING
        )
        
        async with AsyncContextManager(self, "enrich_patient_data"):
            with correlation_context(request_id=request_id):
                self.logger.info(
                    "Starting patient enrichment",
                    extra={
                        "zip_code": patient_context.zip_code,
                        "include_live_intel": include_live_intelligence,
                        "include_census": include_census
                    }
                )
                
                try:
                    # Rate limit check
                    rate_limiter = get_rate_limiter()
                    await rate_limiter.acquire(client_id=client_id)
                    
                    # Build task list
                    tasks = []
                    task_names = []
                    
                    # Get location FIPS codes first (required for Census)
                    location_data = None
                    if include_census:
                        try:
                            location_data = await self._census_service.get_location_from_zip(
                                patient_context.zip_code
                            )
                        except Exception as e:
                            self.logger.warning(f"Failed to get location: {e}")
                            result.add_warning(f"Location lookup failed: {e}")
                    
                    # Schedule Census tasks
                    if include_census and location_data:
                        state_fips, county_fips, county_name = location_data
                        
                        tasks.append(self._fetch_census_data(
                            state_fips, county_fips, 
                            patient_context.zip_code, result
                        ))
                        task_names.append("census_data")
                    
                    # Schedule Live Intelligence task
                    if include_live_intelligence:
                        tasks.append(self._fetch_live_intelligence(
                            patient_context, result
                        ))
                        task_names.append("live_intelligence")
                    
                    # Execute all tasks in parallel
                    if tasks:
                        await asyncio.gather(*tasks, return_exceptions=True)
                    
                    # Calculate overall risk
                    self._calculate_risk_score(result)
                    
                except Exception as e:
                    self.logger.error(
                        f"Enrichment failed: {e}",
                        exc_info=True
                    )
                    result.add_error(str(e))
                
                finally:
                    # Complete the result
                    result.processing_time_ms = int(
                        (time.time() - start_time) * 1000
                    )
                    result.complete()
                    
                    self.logger.info(
                        "Enrichment completed",
                        extra={
                            "request_id": request_id,
                            "status": result.status.value,
                            "processing_time_ms": result.processing_time_ms,
                            "sources_successful": len(result.data_sources_successful),
                            "sources_failed": len(result.data_sources_failed)
                        }
                    )
        
        return result
    
    async def _fetch_census_data(
        self,
        state_fips: str,
        county_fips: str,
        zip_code: str,
        result: EnrichmentResult
    ) -> None:
        """Fetch all Census data sources in parallel"""
        try:
            # Execute Census API calls in parallel
            census_results = await asyncio.gather(
                self._census_service.get_acs_data(state_fips, county_fips, zip_code),
                self._census_service.get_sahie_data(state_fips, county_fips, zip_code),
                self._census_service.get_saipe_data(state_fips, county_fips, zip_code),
                self._census_service.get_cre_data(state_fips, county_fips),
                self._census_service.get_zbp_data(zip_code),
                return_exceptions=True
            )
            
            # Process ACS data
            if not isinstance(census_results[0], Exception) and census_results[0]:
                result.census_data = census_results[0]
                result.mark_source_success(DataSource.CENSUS_ACS)
            elif isinstance(census_results[0], Exception):
                result.add_error(f"ACS: {census_results[0]}", DataSource.CENSUS_ACS)
            
            # Process SAHIE data
            if not isinstance(census_results[1], Exception) and census_results[1]:
                result.health_insurance_data = census_results[1]
                result.mark_source_success(DataSource.CENSUS_SAHIE)
            elif isinstance(census_results[1], Exception):
                result.add_error(f"SAHIE: {census_results[1]}", DataSource.CENSUS_SAHIE)
            
            # Process SAIPE data
            if not isinstance(census_results[2], Exception) and census_results[2]:
                result.income_poverty_data = census_results[2]
                result.mark_source_success(DataSource.CENSUS_SAIPE)
            elif isinstance(census_results[2], Exception):
                result.add_error(f"SAIPE: {census_results[2]}", DataSource.CENSUS_SAIPE)
            
            # Process CRE data (store in census_data or separate field)
            if not isinstance(census_results[3], Exception) and census_results[3]:
                result.mark_source_success(DataSource.CENSUS_CRE)
            
            # Process ZBP data
            if not isinstance(census_results[4], Exception) and census_results[4]:
                result.mark_source_success(DataSource.CENSUS_ZBP)
                
        except Exception as e:
            self.logger.error(f"Census data fetch failed: {e}")
            result.add_error(f"Census batch failed: {e}")
    
    async def _fetch_live_intelligence(
        self,
        patient_context: PatientContext,
        result: EnrichmentResult
    ) -> None:
        """Fetch live intelligence from Gemini"""
        try:
            intelligence = await self._gemini_service.get_live_intelligence(
                patient_context
            )
            
            if intelligence:
                result.live_intelligence = intelligence
                result.mark_source_success(DataSource.GEMINI_WEB_SEARCH)
            
        except Exception as e:
            self.logger.error(f"Live intelligence fetch failed: {e}")
            result.add_error(
                f"Live intelligence: {e}",
                DataSource.GEMINI_WEB_SEARCH
            )
    
    def _calculate_risk_score(self, result: EnrichmentResult) -> None:
        """Calculate overall risk score from enriched data"""
        risk_factors = []
        risk_scores = []
        
        # Census-based risk factors
        if result.census_data:
            if result.census_data.poverty_rate and result.census_data.poverty_rate > 20:
                risk_factors.append(f"High poverty rate: {result.census_data.poverty_rate}%")
                risk_scores.append(0.6)
        
        if result.health_insurance_data:
            if result.health_insurance_data.total_uninsured_rate:
                uninsured = result.health_insurance_data.total_uninsured_rate
                if uninsured > 15:
                    risk_factors.append(f"High uninsured rate: {uninsured}%")
                    risk_scores.append(0.5)
        
        # Live intelligence risk factors
        if result.live_intelligence:
            intel = result.live_intelligence
            
            if intel.drug_supply_risk:
                if intel.drug_supply_risk.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
                    risk_factors.append("Drug supply concerns")
                    risk_scores.append(intel.drug_supply_risk.risk_level.numeric_value)
            
            if intel.outbreak_risk:
                if intel.outbreak_risk.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
                    risk_factors.append("Active disease outbreaks")
                    risk_scores.append(intel.outbreak_risk.risk_level.numeric_value)
            
            if intel.environmental_risk:
                if intel.environmental_risk.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
                    risk_factors.append("Environmental health concerns")
                    risk_scores.append(intel.environmental_risk.risk_level.numeric_value)
        
        # Calculate overall score
        if risk_scores:
            result.overall_risk_score = sum(risk_scores) / len(risk_scores)
        else:
            result.overall_risk_score = 0.3  # Default moderate-low risk
        
        result.risk_factors = risk_factors
    
    async def get_quick_enrichment(
        self,
        zip_code: str,
        medications: List[str] = None,
        conditions: List[str] = None
    ) -> EnrichmentResult:
        """
        Quick enrichment with minimal context.
        
        Convenience method for simpler use cases.
        """
        context = PatientContext(
            zip_code=zip_code,
            medications=medications or [],
            conditions=conditions or []
        )
        
        return await self.enrich_patient_data(context)
    
    async def health_check(self) -> Dict[str, Any]:
        """Check orchestrator and all service health"""
        base_health = await super().health_check()
        
        # Check sub-services
        gemini_health = await self._gemini_service.health_check()
        census_health = await self._census_service.health_check()
        
        return {
            **base_health,
            "services": {
                "gemini": gemini_health,
                "census": census_health
            }
        }
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get orchestrator and all service metrics"""
        base_metrics = super().get_metrics()
        
        return {
            **base_metrics,
            "services": {
                "gemini": self._gemini_service.get_metrics(),
                "census": self._census_service.get_metrics()
            },
            "rate_limiter": get_rate_limiter().get_stats()
        }
