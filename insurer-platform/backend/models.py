"""
ProGen Health Adherence Platform - Database Models
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, Date,
    ForeignKey, JSON, Enum as SQLEnum, Index, Numeric
)
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func
from datetime import datetime
import enum

Base = declarative_base()


# ============ ENUMS ============
class UserRole(str, enum.Enum):
    ADMIN = "admin"
    INSURER = "insurer"
    ANALYST = "analyst"
    VIEWER = "viewer"


class RiskLevel(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class UploadStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


class InterventionStatus(str, enum.Enum):
    PENDING = "pending"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EnrichmentQueueStatus(str, enum.Enum):
    """Status for the enrichment queue processor"""
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


class EnrichmentItemStatus(str, enum.Enum):
    """Status for individual patient enrichment items"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


# ============ USER MODEL ============
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    company_name = Column(String(255), nullable=False)
    full_name = Column(String(255))
    role = Column(String(50), default="insurer")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    patients = relationship("Patient", back_populates="user")
    batch_uploads = relationship("BatchUpload", back_populates="user")
    alerts = relationship("Alert", back_populates="user")


# ============ ZIP CODE GEOMETRY MODEL ============
class ZipCodeGeometry(Base):
    """US ZIP code boundaries and geographic data"""
    __tablename__ = "zip_code_geometry"
    
    id = Column(Integer, primary_key=True, index=True)
    postcode = Column(String(10), unique=True, index=True, nullable=False)
    country_code = Column(String(2), default="US")
    lon = Column(Float, nullable=False)
    lat = Column(Float, nullable=False)
    area = Column(Integer)  # Total area in square meters
    
    # Census metadata from tags
    aland20 = Column(Integer)  # Land area 2020
    awater20 = Column(Integer)  # Water area 2020
    geoid20 = Column(String(10))
    zcta5ce20 = Column(String(10))
    
    # GeoJSON polygon boundaries (stored as JSON)
    geometry = Column(JSON)
    
    created_at = Column(DateTime, default=func.now())
    
    __table_args__ = (
        Index('idx_zip_latlon', 'lat', 'lon'),
    )


# ============ CENSUS ACS DATA MODEL ============
class CensusACSData(Base):
    """American Community Survey (ACS) 5-Year data by ZIP code"""
    __tablename__ = "census_acs_data"
    
    id = Column(Integer, primary_key=True, index=True)
    zip_code = Column(String(10), unique=True, index=True, nullable=False)
    
    # Population
    total_population = Column(Integer)
    
    # Income / Poverty
    median_household_income = Column(Integer)
    population_for_poverty_status = Column(Integer)
    population_below_poverty = Column(Integer)
    poverty_rate_pct = Column(Float)
    
    # Education (population 25+)
    population_25_plus_for_education = Column(Integer)
    bachelors_degree_or_higher_count = Column(Integer)
    pct_bachelors_or_higher = Column(Float)
    
    # Housing
    owner_occupied_units = Column(Integer)
    renter_occupied_units = Column(Integer)
    pct_owner_occupied = Column(Float)
    pct_renter_occupied = Column(Float)
    
    # Rent burden
    renter_households_total = Column(Integer)
    renter_households_rent_over_35pct = Column(Integer)
    pct_rent_burdened_renters = Column(Float)
    
    # Transportation
    households_no_vehicle = Column(Integer)
    
    # Demographics
    white_alone_count = Column(Integer)
    black_alone_count = Column(Integer)
    hispanic_latino_origin_count = Column(Integer)
    
    # Metadata
    data_source = Column(String(100))  # ACS 5-Year 2022, etc
    data_year = Column(String(10))
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


# ============ CENSUS SAHIE DATA MODEL ============
class CensusSAHIEData(Base):
    """Small Area Health Insurance Estimates (SAHIE) by county"""
    __tablename__ = "census_sahie_data"
    
    id = Column(Integer, primary_key=True, index=True)
    state_fips = Column(String(2), nullable=False)
    county_fips = Column(String(3), nullable=False)
    county_name = Column(String(255))
    
    # Insurance coverage
    insured_count = Column(Float)
    uninsured_count = Column(Float)
    insured_percentage = Column(Float)
    uninsured_percentage = Column(Float)
    
    # Metadata
    data_year = Column(String(10))
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index('idx_sahie_state_county', 'state_fips', 'county_fips'),
    )


# ============ CENSUS SAIPE DATA MODEL ============
class CensusSAIPEData(Base):
    """Small Area Income and Poverty Estimates (SAIPE) by county"""
    __tablename__ = "census_saipe_data"
    
    id = Column(Integer, primary_key=True, index=True)
    state_fips = Column(String(2), nullable=False)
    county_fips = Column(String(3), nullable=False)
    county_name = Column(String(255))
    
    # Poverty estimates
    total_poverty_count = Column(Integer)
    poverty_rate_pct = Column(Float)
    children_under_18_poverty_count = Column(Integer)
    children_5_17_poverty_count = Column(Integer)
    poverty_universe_count = Column(Integer)
    
    # Income estimates
    median_household_income = Column(Integer)
    
    # Metadata
    data_year = Column(String(10))
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index('idx_saipe_state_county', 'state_fips', 'county_fips'),
    )


# ============ CENSUS CRE DATA MODEL ============
class CensusCREData(Base):
    """Community Resilience Estimates (CRE) by county"""
    __tablename__ = "census_cre_data"
    
    id = Column(Integer, primary_key=True, index=True)
    state_fips = Column(String(2), nullable=False)
    county_fips = Column(String(3), nullable=False)
    county_name = Column(String(255))
    
    # Population
    population = Column(Integer)
    
    # Vulnerability components (0, 1-2, 3+)
    zero_components_count = Column(Integer)
    zero_components_pct = Column(Float)
    one_two_components_count = Column(Integer)
    one_two_components_pct = Column(Float)
    three_plus_components_count = Column(Integer)
    three_plus_components_pct = Column(Float)
    
    # Calculated vulnerability score (0-1, higher = more vulnerable)
    vulnerability_score = Column(Float)
    risk_level = Column(String(20))  # low, moderate, high
    
    # Metadata
    data_year = Column(String(10))
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    __table_args__ = (
        Index('idx_cre_state_county', 'state_fips', 'county_fips'),
    )


# ============ ZIP CODE BUSINESS PATTERNS DATA MODEL ============
class ZBPData(Base):
    """ZIP Code Business Patterns (ZBP) healthcare facilities by ZIP"""
    __tablename__ = "zbp_data"
    
    id = Column(Integer, primary_key=True, index=True)
    zip_code = Column(String(10), unique=True, index=True, nullable=False)
    
    # Ambulatory health services (NAICS 621)
    ambulatory_health_establishments = Column(Integer, default=0)
    ambulatory_health_employees = Column(Integer, default=0)
    
    # Hospitals (NAICS 622)
    hospital_establishments = Column(Integer, default=0)
    hospital_employees = Column(Integer, default=0)
    
    # Pharmacies (NAICS 446110)
    pharmacy_establishments = Column(Integer, default=0)
    pharmacy_employees = Column(Integer, default=0)
    
    # Grocery stores (NAICS 4451)
    grocery_establishments = Column(Integer, default=0)
    grocery_employees = Column(Integer, default=0)
    
    # Access level assessments
    healthcare_access = Column(String(20))  # high, moderate, limited
    pharmacy_access = Column(String(20))  # high, moderate, limited
    food_access = Column(String(20))  # adequate, limited, food_desert
    
    # Metadata
    data_year = Column(String(10))
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


# ============ ZIP TO COUNTY MAPPING MODEL ============
class ZipCountyMapping(Base):
    """Mapping of ZIP codes to counties for efficient lookups"""
    __tablename__ = "zip_county_mapping"
    
    id = Column(Integer, primary_key=True, index=True)
    zip_code = Column(String(10), unique=True, index=True, nullable=False)
    state_fips = Column(String(2), nullable=False)
    county_fips = Column(String(3), nullable=False)
    state_name = Column(String(100))
    county_name = Column(String(255))
    
    created_at = Column(DateTime, default=func.now())
    
    __table_args__ = (
        Index('idx_zip_county_state', 'state_fips', 'county_fips'),
    )


# ============ PATIENT MODEL ============
class Patient(Base):
    __tablename__ = "patients"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    external_id = Column(String(100), index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    date_of_birth = Column(DateTime)
    zip_code = Column(String(10), index=True, nullable=False)
    gender = Column(String(20))
    
    # Health information
    chronic_conditions = Column(JSON, default=[])
    current_medications = Column(JSON, default=[])
    insurance_type = Column(String(100))
    
    # Risk assessment results
    risk_level = Column(SQLEnum(RiskLevel))
    risk_score = Column(Float)
    adherence_segment = Column(String(100))
    
    # Full enrichment data from API
    enrichment_data = Column(JSON, default={})
    
    # Status
    is_active = Column(Boolean, default=True)
    
    # Timestamps
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="patients")
    assessments = relationship("AdherenceAssessment", back_populates="patient")
    interventions = relationship("InterventionPlan", back_populates="patient")


# ============ ADHERENCE ASSESSMENT MODEL ============
class AdherenceAssessment(Base):
    __tablename__ = "adherence_assessments"
    
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    
    # Assessment results
    assessment_date = Column(DateTime, default=func.now())
    overall_risk_level = Column(String(50), nullable=False)
    risk_score = Column(Float, nullable=False)
    medication_adherence_score = Column(Float)
    care_gap_count = Column(Integer, default=0)
    
    # Risk factors and recommendations
    sdoh_risk_factors = Column(JSON, default=[])
    recommendations = Column(JSON, default=[])
    insurance_segment = Column(String(100))
    
    # Full assessment data
    assessment_data = Column(JSON, default={})
    
    created_at = Column(DateTime, default=func.now())
    
    # Relationships
    patient = relationship("Patient", back_populates="assessments")


# ============ BATCH UPLOAD MODEL ============
class BatchUpload(Base):
    __tablename__ = "batch_uploads"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    filename = Column(String(255), nullable=False)
    total_records = Column(Integer, default=0)
    processed_records = Column(Integer, default=0)
    failed_records = Column(Integer, default=0)
    
    status = Column(SQLEnum(UploadStatus), default=UploadStatus.PENDING)
    results = Column(JSON, default=[])
    
    created_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime)
    
    # Relationships
    user = relationship("User", back_populates="batch_uploads")


# ============ INTERVENTION PLAN MODEL ============
class InterventionPlan(Base):
    __tablename__ = "intervention_plans"
    
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    
    plan_type = Column(String(100), nullable=False)
    priority = Column(String(50), default="normal")
    status = Column(String(50), default="pending")
    
    details = Column(JSON, default={})
    target_date = Column(DateTime)
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    patient = relationship("Patient", back_populates="interventions")


# ============ ALERT MODEL ============
class Alert(Base):
    __tablename__ = "alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    
    alert_type = Column(String(100), nullable=False)
    severity = Column(String(50), default="normal")
    message = Column(Text, nullable=False)
    details = Column(JSON, default={})
    
    is_read = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=func.now())
    
    # Relationships
    user = relationship("User", back_populates="alerts")


# ============ PHARMACY CLAIMS MODEL ============
class PharmacyClaim(Base):
    """Pharmacy claims for PDC calculation"""
    __tablename__ = "pharmacy_claims"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    batch_id = Column(Integer, ForeignKey("batch_uploads.id"))
    
    member_id = Column(String(100), nullable=False, index=True)
    ndc_code = Column(String(11), nullable=False)
    drug_name = Column(String(255))
    fill_date = Column(Date, nullable=False, index=True)
    days_supply = Column(Integer, nullable=False)
    quantity = Column(Numeric(10, 2))
    therapeutic_class = Column(String(100))
    prescriber_npi = Column(String(10))
    pharmacy_npi = Column(String(10))
    
    created_at = Column(DateTime, default=func.now())
    
    # Indexes for common queries
    __table_args__ = (
        Index('idx_claims_member_drug', 'member_id', 'ndc_code'),
        Index('idx_claims_user_date', 'user_id', 'fill_date'),
    )


# ============ PDC CALCULATION MODEL ============
class PDCCalculation(Base):
    """Cached PDC calculations"""
    __tablename__ = "pdc_calculations"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    batch_id = Column(Integer, ForeignKey("batch_uploads.id"))
    
    member_id = Column(String(100), nullable=False, index=True)
    measure_type = Column(String(10), nullable=False)  # MAD, MAH, MAC
    measurement_period_start = Column(Date, nullable=False)
    measurement_period_end = Column(Date, nullable=False)
    days_covered = Column(Integer, nullable=False)
    days_in_period = Column(Integer, nullable=False)
    pdc_score = Column(Numeric(5, 2), nullable=False)
    is_adherent = Column(Boolean, nullable=False)
    fill_count = Column(Integer)
    gap_days = Column(Integer)
    
    calculated_at = Column(DateTime, default=func.now())
    
    __table_args__ = (
        Index('idx_pdc_user_measure', 'user_id', 'measure_type'),
        Index('idx_pdc_member_period', 'member_id', 'measurement_period_end'),
    )


# ============ BENCHMARK SNAPSHOT MODEL ============
class BenchmarkSnapshot(Base):
    """Store benchmark comparisons over time"""
    __tablename__ = "benchmark_snapshots"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    snapshot_date = Column(Date, nullable=False, index=True)
    measure_type = Column(String(10), nullable=False)
    
    client_rate = Column(Numeric(5, 2), nullable=False)
    national_benchmark = Column(Numeric(5, 2))
    state_benchmark = Column(Numeric(5, 2))
    plan_type_benchmark = Column(Numeric(5, 2))
    
    gap_to_4_star = Column(Numeric(5, 2))
    current_star_rating = Column(Integer)
    eligible_members = Column(Integer)
    adherent_members = Column(Integer)
    
    created_at = Column(DateTime, default=func.now())


# ============ INTELLIGENCE BRIEFING MODEL ============
class IntelligenceBriefing(Base):
    """Store generated intelligence briefings"""
    __tablename__ = "intelligence_briefings"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    briefing_date = Column(Date, nullable=False, index=True)
    briefing_type = Column(String(50), default="weekly")  # weekly, monthly, ad-hoc
    
    content = Column(JSON, nullable=False)  # Full briefing JSON
    html_content = Column(Text)  # Rendered HTML version
    
    critical_alerts_count = Column(Integer, default=0)
    action_items_count = Column(Integer, default=0)
    
    is_sent = Column(Boolean, default=False)
    sent_at = Column(DateTime)
    
    created_at = Column(DateTime, default=func.now())


# ============ ROI TRACKING MODEL ============
class ROITracking(Base):
    """Track ROI metrics over time"""
    __tablename__ = "roi_tracking"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    tracking_period_start = Column(Date, nullable=False)
    tracking_period_end = Column(Date, nullable=False)
    
    members_converted = Column(Integer, default=0)
    intervention_cost = Column(Numeric(12, 2))
    estimated_savings = Column(Numeric(12, 2))
    
    events_prevented = Column(JSON, default={})  # hospitalizations, ER visits, etc.
    roi_multiple = Column(Numeric(5, 2))
    
    notes = Column(Text)
    
    created_at = Column(DateTime, default=func.now())


# ============ ENRICHMENT QUEUE MODEL ============
class EnrichmentQueue(Base):
    """
    Manages the background enrichment queue for patients.
    One queue per user - tracks overall status and progress.
    """
    __tablename__ = "enrichment_queues"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    
    # Queue status
    status = Column(SQLEnum(EnrichmentQueueStatus), default=EnrichmentQueueStatus.STOPPED)
    
    # Progress tracking
    total_patients = Column(Integer, default=0)
    processed_patients = Column(Integer, default=0)
    failed_patients = Column(Integer, default=0)
    skipped_patients = Column(Integer, default=0)  # Already enriched
    
    # Current processing info
    current_patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True)
    last_processed_patient_id = Column(Integer, nullable=True)
    
    # Timestamps
    started_at = Column(DateTime, nullable=True)
    paused_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Error tracking
    last_error = Column(Text, nullable=True)
    
    __table_args__ = (
        Index('idx_enrichment_queue_user_status', 'user_id', 'status'),
    )


class EnrichmentQueueItem(Base):
    """
    Individual patient enrichment items in the queue.
    Tracks status for each patient.
    """
    __tablename__ = "enrichment_queue_items"
    
    id = Column(Integer, primary_key=True, index=True)
    queue_id = Column(Integer, ForeignKey("enrichment_queues.id"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    
    # Item status
    status = Column(SQLEnum(EnrichmentItemStatus), default=EnrichmentItemStatus.PENDING)
    priority = Column(Integer, default=0)  # Higher = processed first
    
    # Processing info
    attempts = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    queued_at = Column(DateTime, default=func.now())
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    __table_args__ = (
        Index('idx_queue_item_status', 'queue_id', 'status'),
        Index('idx_queue_item_patient', 'patient_id'),
    )

