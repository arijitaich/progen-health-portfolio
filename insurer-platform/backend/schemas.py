"""
ProGen Health Adherence Platform - Pydantic Schemas
Request/Response models for API endpoints
"""
from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, EmailStr, Field


# ============================================
# User Schemas
# ============================================

class UserBase(BaseModel):
    email: EmailStr
    company_name: str
    full_name: Optional[str] = None


class UserCreate(UserBase):
    password: str = Field(..., min_length=8)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(UserBase):
    id: int
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    company_name: Optional[str] = None
    full_name: Optional[str] = None


# ============================================
# Token Schemas
# ============================================

class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: Optional[str] = None
    user_id: Optional[int] = None


# ============================================
# Patient Schemas
# ============================================

class PatientBase(BaseModel):
    external_id: Optional[str] = None
    first_name: str
    last_name: str
    date_of_birth: Optional[datetime] = None
    zip_code: str
    gender: Optional[str] = None
    chronic_conditions: Optional[List[str]] = []
    current_medications: Optional[List[str]] = []
    insurance_type: Optional[str] = None


class PatientCreate(PatientBase):
    pass


class PatientResponse(PatientBase):
    id: int
    user_id: int
    risk_level: Optional[str] = None
    risk_score: Optional[float] = None
    adherence_segment: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    enrichment_data: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class PatientEnrichmentRequest(BaseModel):
    zip_code: str
    age: Optional[int] = None
    gender: Optional[str] = None
    chronic_conditions: Optional[List[str]] = []
    current_medications: Optional[List[str]] = []
    insurance_type: Optional[str] = None
    recent_hospitalizations: Optional[int] = 0
    missed_appointments_last_year: Optional[int] = 0
    pharmacy_distance_miles: Optional[float] = None
    grocery_distance_miles: Optional[float] = None  # For food desert detection from Google Maps
    grocery_count_nearby: Optional[int] = None  # Number of grocery stores within radius


class PatientEnrichmentResponse(BaseModel):
    patient_id: Optional[int] = None
    risk_assessment: Dict[str, Any]
    medication_adherence: Dict[str, Any]
    sdoh_factors: Dict[str, Any]
    care_gaps: Dict[str, Any]
    recommendations: Dict[str, Any]
    insurance_analytics: Dict[str, Any]
    raw_enrichment_data: Optional[Dict[str, Any]] = None
    live_intelligence: Optional[Dict[str, Any]] = None


# ============================================
# Assessment Schemas
# ============================================

class AdherenceAssessmentCreate(BaseModel):
    patient_id: int
    assessment_data: Dict[str, Any]


class AdherenceAssessmentResponse(BaseModel):
    id: int
    patient_id: int
    assessment_date: datetime
    overall_risk_level: str
    risk_score: float
    medication_adherence_score: Optional[float] = None
    care_gap_count: int
    sdoh_risk_factors: List[str]
    recommendations: List[str]
    insurance_segment: Optional[str] = None
    assessment_data: Dict[str, Any]

    class Config:
        from_attributes = True


# ============================================
# Batch Upload Schemas
# ============================================

class BatchUploadCreate(BaseModel):
    filename: str


class BatchUploadResponse(BaseModel):
    id: int
    user_id: int
    filename: str
    total_records: int
    processed_records: int
    failed_records: int
    status: str
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class BatchUploadProgress(BaseModel):
    batch_id: int
    status: str
    total: int
    processed: int
    failed: int
    progress_percentage: float


# ============================================
# Intervention Plan Schemas
# ============================================

class InterventionPlanCreate(BaseModel):
    patient_id: int
    plan_type: str
    priority: str
    details: Dict[str, Any]
    target_date: Optional[datetime] = None


class InterventionPlanResponse(BaseModel):
    id: int
    patient_id: int
    plan_type: str
    priority: str
    status: str
    details: Dict[str, Any]
    target_date: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============================================
# Dashboard & Analytics Schemas
# ============================================

class DashboardStats(BaseModel):
    total_patients: int
    high_risk_patients: int
    critical_patients: int
    avg_risk_score: float
    patients_by_segment: Dict[str, int]
    risk_distribution: Dict[str, int]
    recent_assessments: int
    pending_interventions: int


class RiskTrendData(BaseModel):
    date: str
    critical: int
    high: int
    medium: int
    low: int


class SegmentAnalytics(BaseModel):
    segment_name: str
    patient_count: int
    avg_risk_score: float
    common_risk_factors: List[str]
    recommended_interventions: List[str]


class GeographicAnalytics(BaseModel):
    zip_code: str
    patient_count: int
    avg_risk_score: float
    risk_level: str
    sdoh_concerns: List[str]


# ============================================
# Report Schemas
# ============================================

class ReportRequest(BaseModel):
    report_type: str  # "risk_summary", "segment_analysis", "geographic", "intervention_effectiveness"
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    filters: Optional[Dict[str, Any]] = {}


class ReportResponse(BaseModel):
    report_id: str
    report_type: str
    generated_at: datetime
    data: Dict[str, Any]
    summary: str


# ============================================
# Alert Schemas
# ============================================

class AlertResponse(BaseModel):
    id: int
    alert_type: str
    severity: str
    patient_id: Optional[int] = None
    message: str
    created_at: datetime
    is_read: bool
    details: Optional[Dict[str, Any]] = None


class AlertSettings(BaseModel):
    risk_threshold: float = 0.75
    enable_email: bool = True
    enable_dashboard: bool = True
    alert_types: List[str] = ["critical_risk", "care_gap", "intervention_due"]
