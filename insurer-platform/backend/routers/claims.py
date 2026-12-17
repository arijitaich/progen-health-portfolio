"""
ProGen Health Adherence Platform - Claims Router
Claims data upload and PDC calculation endpoints
"""
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, date, timedelta
import csv
import io
import json
import os

from database import get_db
from models import User, Patient, BatchUpload, UploadStatus
from auth import get_current_active_user

# Import services
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services.pdc_calculator import PDCCalculator, PharmacyClaim, parse_claims_from_csv

router = APIRouter(prefix="/api/claims", tags=["Claims & PDC"])


# ========== REQUEST/RESPONSE SCHEMAS ==========

class ClaimsUploadResponse(BaseModel):
    """Response after claims upload"""
    upload_id: int
    filename: str
    total_records: int
    status: str
    message: str


class PDCCalculationRequest(BaseModel):
    """Request to calculate PDC for uploaded claims"""
    measurement_start: Optional[date] = None
    measurement_end: Optional[date] = None
    measure_types: List[str] = Field(["MAD", "MAH", "MAC"], description="Measures to calculate")


class PDCResultResponse(BaseModel):
    """PDC calculation results"""
    measure_type: str
    eligible_members: int
    adherent_members: int
    adherence_rate: float
    average_pdc: float
    distribution: Dict[str, int]


class MemberPDCResponse(BaseModel):
    """Individual member PDC result"""
    member_id: str
    measure_type: str
    pdc_score: float
    is_adherent: bool
    gap_days: int
    fill_count: int


class ColumnMappingRequest(BaseModel):
    """Custom column mapping for CSV upload"""
    member_id: str = "member_id"
    ndc_code: str = "ndc_code"
    drug_name: str = "drug_name"
    fill_date: str = "fill_date"
    days_supply: str = "days_supply"
    quantity: Optional[str] = "quantity"


# In-memory claims storage (in production, use database)
_claims_storage: Dict[int, List[Dict]] = {}
_pdc_results: Dict[int, Dict] = {}


# ========== ENDPOINTS ==========

@router.post("/upload", response_model=ClaimsUploadResponse)
async def upload_claims_file(
    file: UploadFile = File(...),
    column_mapping: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Upload pharmacy claims data file (CSV)
    
    Expected columns (or use custom column_mapping):
    - member_id: Unique patient identifier
    - ndc_code: 11-digit National Drug Code
    - drug_name: Medication name
    - fill_date: Date filled (YYYY-MM-DD or MM/DD/YYYY)
    - days_supply: Number of days medication covers
    - quantity (optional): Units dispensed
    """
    # Validate file type
    if not file.filename.endswith(('.csv', '.CSV')):
        raise HTTPException(status_code=400, detail="Only CSV files are supported")
    
    # Read file content
    content = await file.read()
    text_content = content.decode('utf-8')
    
    # Parse CSV
    reader = csv.DictReader(io.StringIO(text_content))
    rows = list(reader)
    
    if not rows:
        raise HTTPException(status_code=400, detail="CSV file is empty")
    
    # Create batch upload record
    batch = BatchUpload(
        user_id=current_user.id,
        filename=file.filename,
        total_records=len(rows),
        processed_records=0,
        failed_records=0,
        status=UploadStatus.PROCESSING
    )
    db.add(batch)
    await db.commit()
    await db.refresh(batch)
    
    # Parse column mapping if provided
    mapping = None
    if column_mapping:
        try:
            mapping = json.loads(column_mapping)
        except json.JSONDecodeError:
            pass
    
    # Store claims data
    _claims_storage[batch.id] = rows
    
    # Update status
    batch.status = UploadStatus.COMPLETED
    batch.processed_records = len(rows)
    await db.commit()
    
    return ClaimsUploadResponse(
        upload_id=batch.id,
        filename=file.filename,
        total_records=len(rows),
        status="completed",
        message=f"Successfully uploaded {len(rows)} claims records. Use /api/claims/{batch.id}/calculate-pdc to calculate adherence."
    )


@router.post("/{upload_id}/calculate-pdc")
async def calculate_pdc(
    upload_id: int,
    request: PDCCalculationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Calculate PDC (Proportion of Days Covered) for uploaded claims
    
    Calculates HEDIS-compliant medication adherence for:
    - MAD: Diabetes medications
    - MAH: Hypertension (RAS antagonists)
    - MAC: Cholesterol (Statins)
    """
    # Get claims data
    if upload_id not in _claims_storage:
        raise HTTPException(status_code=404, detail="Upload not found or expired")
    
    claims_data = _claims_storage[upload_id]
    
    # Set measurement period
    measurement_end = request.measurement_end or date.today()
    measurement_start = request.measurement_start or (measurement_end - timedelta(days=365))
    
    # Parse claims
    claims = parse_claims_from_csv(claims_data)
    
    if not claims:
        raise HTTPException(status_code=400, detail="No valid claims found in uploaded data")
    
    # Calculate PDC
    calculator = PDCCalculator()
    results = calculator.calculate_all_measures(
        all_claims=claims,
        measurement_start=measurement_start,
        measurement_end=measurement_end
    )
    
    # Store results
    _pdc_results[upload_id] = results
    
    return results


@router.get("/{upload_id}/pdc-results")
async def get_pdc_results(
    upload_id: int,
    current_user: User = Depends(get_current_active_user)
):
    """
    Get cached PDC calculation results
    """
    if upload_id not in _pdc_results:
        raise HTTPException(status_code=404, detail="PDC results not found. Run calculate-pdc first.")
    
    return _pdc_results[upload_id]


@router.get("/{upload_id}/intervention-targets")
async def get_intervention_targets(
    upload_id: int,
    measure_type: str = "MAD",
    target_pdc: float = 80.0,
    current_user: User = Depends(get_current_active_user)
):
    """
    Get prioritized intervention targets
    
    Returns members segmented by intervention difficulty:
    - immediate: PDC 75-79.9% (small nudge needed)
    - short_term: PDC 65-74.9% (moderate intervention)
    - intensive: PDC 50-64.9% (intensive support)
    - challenging: PDC < 50% (major barriers)
    """
    if upload_id not in _pdc_results:
        raise HTTPException(status_code=404, detail="PDC results not found. Run calculate-pdc first.")
    
    results = _pdc_results[upload_id]
    measure_data = results.get("measures", {}).get(measure_type)
    
    if not measure_data:
        raise HTTPException(status_code=404, detail=f"No results for measure type {measure_type}")
    
    # Get claims and recalculate with member details
    if upload_id not in _claims_storage:
        raise HTTPException(status_code=404, detail="Claims data expired")
    
    claims_data = _claims_storage[upload_id]
    claims = parse_claims_from_csv(claims_data)
    
    calculator = PDCCalculator()
    
    # Calculate member-level results
    measurement_end = date.today()
    measurement_start = measurement_end - timedelta(days=365)
    
    population_result = calculator.calculate_population_pdc(
        all_claims=claims,
        measure_type=measure_type,
        measurement_start=measurement_start,
        measurement_end=measurement_end
    )
    
    # This would need the actual member results stored - for now return structure
    return {
        "measure_type": measure_type,
        "target_pdc": target_pdc,
        "summary": {
            "eligible_members": population_result.get("eligible_members", 0),
            "non_adherent": population_result.get("non_adherent_members", 0),
            "close_to_threshold": len(population_result.get("members_close_to_threshold", []))
        },
        "gap_opportunities": population_result.get("gap_opportunities", {}),
        "recommendations": [
            {
                "segment": "immediate",
                "description": "Members with PDC 75-79.9%",
                "intervention": "SMS reminders, refill alerts",
                "expected_conversion": "60-70%"
            },
            {
                "segment": "short_term", 
                "description": "Members with PDC 65-74.9%",
                "intervention": "Pharmacist calls, medication sync",
                "expected_conversion": "40-50%"
            },
            {
                "segment": "intensive",
                "description": "Members with PDC 50-64.9%",
                "intervention": "MTM program, PAP enrollment",
                "expected_conversion": "25-35%"
            }
        ]
    }


@router.post("/sample-upload")
async def create_sample_claims(
    member_count: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate sample claims data for testing
    
    Creates realistic pharmacy claims for testing PDC calculations.
    """
    import random
    
    # Drug lists by category
    diabetes_drugs = ["Metformin 500mg", "Metformin 1000mg", "Glipizide 5mg", "Januvia 100mg", "Ozempic 1mg"]
    hypertension_drugs = ["Lisinopril 10mg", "Lisinopril 20mg", "Losartan 50mg", "Amlodipine 5mg"]
    cholesterol_drugs = ["Atorvastatin 20mg", "Atorvastatin 40mg", "Rosuvastatin 10mg", "Simvastatin 20mg"]
    
    claims = []
    today = date.today()
    
    for i in range(member_count):
        member_id = f"MEM{i+1:05d}"
        
        # Randomly assign conditions (some members have multiple)
        has_diabetes = random.random() < 0.4
        has_hypertension = random.random() < 0.5
        has_cholesterol = random.random() < 0.35
        
        # Simulate adherence patterns
        adherence_level = random.choice(["high", "medium", "low", "very_low"])
        
        if adherence_level == "high":
            fill_probability = 0.95
        elif adherence_level == "medium":
            fill_probability = 0.80
        elif adherence_level == "low":
            fill_probability = 0.65
        else:
            fill_probability = 0.45
        
        # Generate fills for each condition
        for month in range(12):
            fill_date = today - timedelta(days=30 * (12 - month) + random.randint(-5, 5))
            
            if has_diabetes and random.random() < fill_probability:
                drug = random.choice(diabetes_drugs)
                claims.append({
                    "member_id": member_id,
                    "ndc_code": f"0000{random.randint(10000, 99999)}",
                    "drug_name": drug,
                    "fill_date": fill_date.strftime("%Y-%m-%d"),
                    "days_supply": random.choice([30, 30, 30, 90]),
                    "quantity": 30
                })
            
            if has_hypertension and random.random() < fill_probability:
                drug = random.choice(hypertension_drugs)
                claims.append({
                    "member_id": member_id,
                    "ndc_code": f"0001{random.randint(10000, 99999)}",
                    "drug_name": drug,
                    "fill_date": fill_date.strftime("%Y-%m-%d"),
                    "days_supply": random.choice([30, 30, 30, 90]),
                    "quantity": 30
                })
            
            if has_cholesterol and random.random() < fill_probability:
                drug = random.choice(cholesterol_drugs)
                claims.append({
                    "member_id": member_id,
                    "ndc_code": f"0002{random.randint(10000, 99999)}",
                    "drug_name": drug,
                    "fill_date": fill_date.strftime("%Y-%m-%d"),
                    "days_supply": random.choice([30, 30, 30, 90]),
                    "quantity": 30
                })
    
    # Create batch record
    batch = BatchUpload(
        user_id=current_user.id,
        filename="sample_claims.csv",
        total_records=len(claims),
        processed_records=len(claims),
        failed_records=0,
        status=UploadStatus.COMPLETED
    )
    db.add(batch)
    await db.commit()
    await db.refresh(batch)
    
    # Store claims
    _claims_storage[batch.id] = claims
    
    return {
        "upload_id": batch.id,
        "total_claims": len(claims),
        "unique_members": member_count,
        "message": f"Created {len(claims)} sample claims for {member_count} members. Use /api/claims/{batch.id}/calculate-pdc to calculate adherence."
    }


@router.get("/uploads")
async def list_uploads(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    List all claims uploads for the current user
    """
    result = await db.execute(
        select(BatchUpload)
        .where(BatchUpload.user_id == current_user.id)
        .order_by(BatchUpload.created_at.desc())
        .limit(20)
    )
    uploads = result.scalars().all()
    
    return {
        "uploads": [
            {
                "id": u.id,
                "filename": u.filename,
                "total_records": u.total_records,
                "status": u.status.value,
                "created_at": u.created_at.isoformat(),
                "has_cached_results": u.id in _pdc_results
            }
            for u in uploads
        ]
    }
