"""
ProGen Healthcare AI - Domain Enums

Provides type-safe enumerations for domain concepts.
"""

from enum import Enum, auto


class RiskLevel(str, Enum):
    """Risk severity levels"""
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"
    
    @classmethod
    def from_score(cls, score: float) -> "RiskLevel":
        """Convert numeric score to risk level"""
        if score >= 0.8:
            return cls.CRITICAL
        elif score >= 0.6:
            return cls.HIGH
        elif score >= 0.4:
            return cls.MODERATE
        elif score >= 0:
            return cls.LOW
        return cls.UNKNOWN
    
    @property
    def numeric_value(self) -> float:
        """Get numeric representation"""
        mapping = {
            self.LOW: 0.2,
            self.MODERATE: 0.4,
            self.HIGH: 0.7,
            self.CRITICAL: 0.9,
            self.UNKNOWN: 0.5,
        }
        return mapping.get(self, 0.5)


class IntelligenceCategory(str, Enum):
    """Live Intelligence categories"""
    DRUG_SUPPLY_RISK = "drug_supply_risk"
    OUTBREAK_RISK = "outbreak_risk"
    ENVIRONMENTAL_RISK = "environmental_risk"
    ASSISTANCE_PROGRAMS = "assistance_programs"


class DataSource(str, Enum):
    """External data sources"""
    CENSUS_ACS = "census_acs"
    CENSUS_SAHIE = "census_sahie"
    CENSUS_SAIPE = "census_saipe"
    CENSUS_CRE = "census_cre"
    CENSUS_ZBP = "census_zbp"
    GEMINI_WEB_SEARCH = "gemini_web_search"
    FDA_DATABASE = "fda_database"
    CDC_DATA = "cdc_data"
    EPA_DATA = "epa_data"


class EnrichmentStatus(str, Enum):
    """Status of enrichment operation"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL = "partial"  # Some sources succeeded
    FAILED = "failed"
    TIMEOUT = "timeout"


class InsuranceType(str, Enum):
    """Insurance coverage types"""
    PRIVATE = "private"
    PUBLIC = "public"
    MEDICARE = "medicare"
    MEDICAID = "medicaid"
    DUAL_ELIGIBLE = "dual_eligible"
    UNINSURED = "uninsured"
    UNKNOWN = "unknown"


class AgeGroup(str, Enum):
    """Age group classifications"""
    PEDIATRIC = "pediatric"  # 0-17
    YOUNG_ADULT = "young_adult"  # 18-34
    ADULT = "adult"  # 35-54
    MIDDLE_AGE = "middle_age"  # 55-64
    SENIOR = "senior"  # 65+
    
    @classmethod
    def from_age(cls, age: int) -> "AgeGroup":
        """Determine age group from numeric age"""
        if age < 18:
            return cls.PEDIATRIC
        elif age < 35:
            return cls.YOUNG_ADULT
        elif age < 55:
            return cls.ADULT
        elif age < 65:
            return cls.MIDDLE_AGE
        return cls.SENIOR


class ChronicConditionCategory(str, Enum):
    """Categories of chronic conditions"""
    CARDIOVASCULAR = "cardiovascular"
    RESPIRATORY = "respiratory"
    METABOLIC = "metabolic"
    NEUROLOGICAL = "neurological"
    MUSCULOSKELETAL = "musculoskeletal"
    MENTAL_HEALTH = "mental_health"
    ONCOLOGY = "oncology"
    IMMUNOLOGICAL = "immunological"
    RENAL = "renal"
    GASTROINTESTINAL = "gastrointestinal"
    OTHER = "other"


class SocialDeterminantCategory(str, Enum):
    """Social Determinants of Health (SDOH) categories"""
    ECONOMIC_STABILITY = "economic_stability"
    EDUCATION_ACCESS = "education_access"
    HEALTHCARE_ACCESS = "healthcare_access"
    NEIGHBORHOOD_ENVIRONMENT = "neighborhood_environment"
    SOCIAL_COMMUNITY = "social_community"


class MedicationStatus(str, Enum):
    """Medication availability/status"""
    AVAILABLE = "available"
    SHORTAGE = "shortage"
    DISCONTINUED = "discontinued"
    RECALL = "recall"
    BACKORDER = "backorder"
    UNKNOWN = "unknown"


class APIStatus(str, Enum):
    """External API status"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    UNKNOWN = "unknown"
