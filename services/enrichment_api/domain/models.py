"""
ProGen Healthcare AI - Domain Models

Enterprise-grade domain models using Pydantic for validation.
Implements immutable value objects and rich domain entities.
"""

from datetime import datetime, date
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, model_validator
from decimal import Decimal
import hashlib

from .enums import (
    RiskLevel,
    IntelligenceCategory,
    DataSource,
    EnrichmentStatus,
    InsuranceType,
    AgeGroup,
    MedicationStatus,
)


# =============================================================================
# VALUE OBJECTS (Immutable)
# =============================================================================

class GeoLocation(BaseModel):
    """Geographic location value object"""
    zip_code: str = Field(..., min_length=5, max_length=10)
    city: Optional[str] = None
    state: Optional[str] = None
    county: Optional[str] = None
    fips_code: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    
    class Config:
        frozen = True
    
    @field_validator('zip_code')
    @classmethod
    def validate_zip(cls, v: str) -> str:
        # Remove non-numeric characters for validation
        numeric = ''.join(filter(str.isdigit, v))
        if len(numeric) < 5:
            raise ValueError("ZIP code must have at least 5 digits")
        return v


class Citation(BaseModel):
    """Source citation for intelligence data"""
    title: str
    url: Optional[str] = None
    source: str
    accessed_at: datetime = Field(default_factory=datetime.utcnow)
    relevance_score: Optional[float] = Field(None, ge=0, le=1)
    
    class Config:
        frozen = True


class DateRange(BaseModel):
    """Date range value object"""
    start_date: date
    end_date: date
    
    class Config:
        frozen = True
    
    @model_validator(mode='after')
    def validate_range(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be >= start_date")
        return self


# =============================================================================
# PATIENT CONTEXT
# =============================================================================

class MedicationInfo(BaseModel):
    """Medication information"""
    name: str
    generic_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    ndc_code: Optional[str] = None
    status: MedicationStatus = MedicationStatus.UNKNOWN
    
    def __hash__(self):
        return hash(self.name.lower())


class DiagnosisInfo(BaseModel):
    """Diagnosis information"""
    name: str
    icd10_code: Optional[str] = None
    diagnosed_date: Optional[date] = None
    is_chronic: bool = False
    severity: Optional[str] = None


class PatientContext(BaseModel):
    """
    Patient context for enrichment requests.
    
    Contains all necessary patient information for risk assessment
    without any PHI/PII identifiers.
    """
    # Location
    zip_code: str = Field(..., min_length=5)
    city: Optional[str] = None
    state: Optional[str] = None
    
    # Demographics (anonymized)
    age: Optional[int] = Field(None, ge=0, le=150)
    gender: Optional[str] = None
    
    # Clinical context
    medications: List[str] = Field(default_factory=list)
    conditions: List[str] = Field(default_factory=list)
    icd10_codes: List[str] = Field(default_factory=list)
    
    # Insurance
    insurance_type: Optional[InsuranceType] = None
    
    # Request metadata
    request_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    @property
    def age_group(self) -> Optional[AgeGroup]:
        """Get patient's age group"""
        if self.age is not None:
            return AgeGroup.from_age(self.age)
        return None
    
    @property
    def location(self) -> GeoLocation:
        """Get location as value object"""
        return GeoLocation(
            zip_code=self.zip_code,
            city=self.city,
            state=self.state
        )
    
    def get_context_hash(self) -> str:
        """Generate hash for caching purposes"""
        key_parts = [
            self.zip_code,
            str(sorted(self.medications)),
            str(sorted(self.conditions)),
            str(self.age_group.value if self.age_group else "")
        ]
        return hashlib.sha256("|".join(key_parts).encode()).hexdigest()[:16]


# =============================================================================
# LIVE INTELLIGENCE RESULTS
# =============================================================================

class BaseIntelligenceResult(BaseModel):
    """Base class for intelligence results"""
    summary: str
    risk_level: RiskLevel = RiskLevel.UNKNOWN
    confidence: float = Field(0.5, ge=0, le=1)
    citations: List[Citation] = Field(default_factory=list)
    raw_analysis: Optional[str] = None
    retrieved_at: datetime = Field(default_factory=datetime.utcnow)
    
    def add_citation(self, citation: Citation) -> None:
        """Add a citation to results"""
        self.citations.append(citation)


class DrugSupplyRisk(BaseIntelligenceResult):
    """Drug supply chain risk assessment"""
    category: IntelligenceCategory = IntelligenceCategory.DRUG_SUPPLY_RISK
    affected_medications: List[str] = Field(default_factory=list)
    shortage_details: Optional[str] = None
    alternative_recommendations: List[str] = Field(default_factory=list)
    fda_status: Optional[str] = None


class OutbreakRisk(BaseIntelligenceResult):
    """Disease outbreak risk assessment"""
    category: IntelligenceCategory = IntelligenceCategory.OUTBREAK_RISK
    active_outbreaks: List[str] = Field(default_factory=list)
    affected_regions: List[str] = Field(default_factory=list)
    prevention_recommendations: List[str] = Field(default_factory=list)
    cdc_alerts: List[str] = Field(default_factory=list)


class EnvironmentalRisk(BaseIntelligenceResult):
    """Environmental health risk assessment"""
    category: IntelligenceCategory = IntelligenceCategory.ENVIRONMENTAL_RISK
    air_quality_index: Optional[int] = None
    water_quality_alerts: List[str] = Field(default_factory=list)
    climate_risks: List[str] = Field(default_factory=list)
    health_advisories: List[str] = Field(default_factory=list)


class AssistanceProgram(BaseModel):
    """Individual assistance program"""
    name: str
    description: str
    eligibility_criteria: Optional[str] = None
    application_url: Optional[str] = None
    phone_number: Optional[str] = None
    coverage_type: Optional[str] = None


class AssistanceProgramsResult(BaseIntelligenceResult):
    """Available assistance programs"""
    category: IntelligenceCategory = IntelligenceCategory.ASSISTANCE_PROGRAMS
    programs: List[AssistanceProgram] = Field(default_factory=list)
    total_programs_found: int = 0
    eligibility_notes: Optional[str] = None


class LiveIntelligenceResult(BaseModel):
    """
    Aggregated live intelligence results.
    
    Contains all four categories of real-time intelligence.
    """
    drug_supply_risk: Optional[DrugSupplyRisk] = None
    outbreak_risk: Optional[OutbreakRisk] = None
    environmental_risk: Optional[EnvironmentalRisk] = None
    assistance_programs: Optional[AssistanceProgramsResult] = None
    
    # Metadata
    overall_risk_level: RiskLevel = RiskLevel.UNKNOWN
    processing_time_ms: Optional[int] = None
    data_sources_used: List[DataSource] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    @model_validator(mode='after')
    def calculate_overall_risk(self):
        """Calculate overall risk from component risks"""
        risks = []
        if self.drug_supply_risk:
            risks.append(self.drug_supply_risk.risk_level.numeric_value)
        if self.outbreak_risk:
            risks.append(self.outbreak_risk.risk_level.numeric_value)
        if self.environmental_risk:
            risks.append(self.environmental_risk.risk_level.numeric_value)
        
        if risks:
            avg_risk = sum(risks) / len(risks)
            self.overall_risk_level = RiskLevel.from_score(avg_risk)
        
        return self


# =============================================================================
# CENSUS DATA MODELS
# =============================================================================

class CensusData(BaseModel):
    """Census demographic data"""
    zip_code: str
    total_population: Optional[int] = None
    median_age: Optional[float] = None
    median_household_income: Optional[Decimal] = None
    poverty_rate: Optional[float] = None
    
    # Age distribution
    population_under_18: Optional[int] = None
    population_18_to_64: Optional[int] = None
    population_65_plus: Optional[int] = None
    
    # Education
    high_school_grad_rate: Optional[float] = None
    bachelors_degree_rate: Optional[float] = None
    
    # Housing
    owner_occupied_rate: Optional[float] = None
    median_home_value: Optional[Decimal] = None
    
    data_year: Optional[int] = None
    source: DataSource = DataSource.CENSUS_ACS


class HealthInsuranceData(BaseModel):
    """Health insurance coverage data (SAHIE)"""
    zip_code: str
    state: Optional[str] = None
    county: Optional[str] = None
    
    # Coverage rates
    total_uninsured_rate: Optional[float] = None
    under_65_uninsured_rate: Optional[float] = None
    private_coverage_rate: Optional[float] = None
    public_coverage_rate: Optional[float] = None
    
    # Breakdown by age
    under_19_uninsured: Optional[float] = None
    age_19_to_64_uninsured: Optional[float] = None
    
    data_year: Optional[int] = None
    source: DataSource = DataSource.CENSUS_SAHIE


class IncomePovertyData(BaseModel):
    """Income and poverty data (SAIPE)"""
    zip_code: str
    state: Optional[str] = None
    county: Optional[str] = None
    
    median_household_income: Optional[Decimal] = None
    poverty_count: Optional[int] = None
    poverty_rate: Optional[float] = None
    
    # Child poverty
    child_poverty_count: Optional[int] = None
    child_poverty_rate: Optional[float] = None
    
    data_year: Optional[int] = None
    source: DataSource = DataSource.CENSUS_SAIPE


# =============================================================================
# ENRICHMENT RESULT (AGGREGATE)
# =============================================================================

class EnrichmentResult(BaseModel):
    """
    Complete enrichment result aggregate.
    
    Contains all enriched data for a patient context.
    """
    # Request info
    request_id: str
    patient_context: PatientContext
    status: EnrichmentStatus = EnrichmentStatus.PENDING
    
    # Enriched data
    census_data: Optional[CensusData] = None
    health_insurance_data: Optional[HealthInsuranceData] = None
    income_poverty_data: Optional[IncomePovertyData] = None
    live_intelligence: Optional[LiveIntelligenceResult] = None
    
    # Risk assessment
    overall_risk_score: Optional[float] = Field(None, ge=0, le=1)
    risk_factors: List[str] = Field(default_factory=list)
    
    # Metadata
    processing_started_at: datetime = Field(default_factory=datetime.utcnow)
    processing_completed_at: Optional[datetime] = None
    processing_time_ms: Optional[int] = None
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    data_sources_successful: List[DataSource] = Field(default_factory=list)
    data_sources_failed: List[DataSource] = Field(default_factory=list)
    
    def complete(self) -> None:
        """Mark enrichment as complete"""
        self.processing_completed_at = datetime.utcnow()
        if self.processing_started_at:
            delta = self.processing_completed_at - self.processing_started_at
            self.processing_time_ms = int(delta.total_seconds() * 1000)
        
        # Determine final status
        if self.errors and not self.data_sources_successful:
            self.status = EnrichmentStatus.FAILED
        elif self.errors:
            self.status = EnrichmentStatus.PARTIAL
        else:
            self.status = EnrichmentStatus.COMPLETED
    
    def add_error(self, error: str, source: Optional[DataSource] = None) -> None:
        """Add error to result"""
        self.errors.append(error)
        if source:
            self.data_sources_failed.append(source)
    
    def add_warning(self, warning: str) -> None:
        """Add warning to result"""
        self.warnings.append(warning)
    
    def mark_source_success(self, source: DataSource) -> None:
        """Mark a data source as successful"""
        if source not in self.data_sources_successful:
            self.data_sources_successful.append(source)
