"""
ProGen Healthcare AI - Domain Layer

Contains:
- Domain models
- DTOs (Data Transfer Objects)
- Value objects
- Enums
"""

from .models import (
    PatientContext,
    MedicationInfo,
    LiveIntelligenceResult,
    DrugSupplyRisk,
    OutbreakRisk,
    EnvironmentalRisk,
    AssistanceProgram,
    EnrichmentResult,
    CensusData,
    HealthInsuranceData,
    IncomePovertyData,
)

from .enums import (
    RiskLevel,
    IntelligenceCategory,
    DataSource,
    EnrichmentStatus,
)

__all__ = [
    # Models
    "PatientContext",
    "MedicationInfo",
    "LiveIntelligenceResult",
    "DrugSupplyRisk",
    "OutbreakRisk",
    "EnvironmentalRisk",
    "AssistanceProgram",
    "EnrichmentResult",
    "CensusData",
    "HealthInsuranceData",
    "IncomePovertyData",
    # Enums
    "RiskLevel",
    "IntelligenceCategory",
    "DataSource",
    "EnrichmentStatus",
]
