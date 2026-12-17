"""
ProGen Health Adherence Platform - Briefings Router
Automated intelligence briefing endpoints
"""
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timedelta
import os

from database import get_db
from models import User, Patient
from auth import get_current_active_user

# Import services
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services.briefing_generator import BriefingGenerator

router = APIRouter(prefix="/api/briefings", tags=["Intelligence Briefings"])

# In-memory cache for the latest briefing (per user)
_briefing_cache: Dict[int, Dict] = {}


# ========== REQUEST/RESPONSE SCHEMAS ==========

class BriefingRequest(BaseModel):
    """Request for generating a briefing"""
    client_name: Optional[str] = Field(None, description="Client/plan name")
    diabetes_rate: float = Field(78, ge=0, le=100)
    diabetes_members: int = Field(4000, ge=0)
    hypertension_rate: float = Field(80, ge=0, le=100)
    hypertension_members: int = Field(5000, ge=0)
    cholesterol_rate: float = Field(76, ge=0, le=100)
    cholesterol_members: int = Field(3500, ge=0)
    total_members: int = Field(10000, ge=0)
    drug_alerts: Optional[List[Dict]] = Field(default_factory=list, description="Active drug alerts")


class DrugAlert(BaseModel):
    """Drug alert for briefing"""
    title: str
    description: str
    severity: str = "high"  # critical, high, medium, low
    affected_count: int = 0
    action: str = "Review affected members"
    source: str = "FDA/CDC"


# ========== ENDPOINTS ==========

@router.get("/latest")
async def get_latest_briefing(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get the most recent briefing for this user
    
    Returns the cached briefing if available, or generates a sample one.
    """
    user_id = current_user.id
    
    if user_id in _briefing_cache:
        return _briefing_cache[user_id]
    
    # No cached briefing - return None (frontend will show prompt to generate)
    return None


@router.get("/priority-members")
async def get_priority_members(
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get priority members for intervention
    
    Returns members with low adherence or high risk scores.
    """
    # Get high-risk patients
    result = await db.execute(
        select(Patient)
        .where(Patient.user_id == current_user.id)
        .where(Patient.risk_score >= 0.6)
        .order_by(Patient.risk_score.desc())
        .limit(limit)
    )
    patients = result.scalars().all()
    
    priority_members = []
    for p in patients:
        # Determine condition based on chronic conditions
        condition = "Multiple conditions"
        if p.chronic_conditions:
            if "diabetes" in str(p.chronic_conditions).lower():
                condition = "Diabetes"
            elif "hypertension" in str(p.chronic_conditions).lower():
                condition = "Hypertension"
            elif "cholesterol" in str(p.chronic_conditions).lower():
                condition = "High Cholesterol"
        
        priority_members.append({
            "patient_id": p.id,
            "name": f"{p.first_name} {p.last_name}",
            "condition": condition,
            "pdc": round(1.0 - p.risk_score, 2),  # Inverse of risk as PDC estimate
            "gap_days": int(p.risk_score * 30),  # Estimate gap days from risk
            "risk_level": p.risk_level
        })
    
    return priority_members


@router.post("/generate")
async def generate_briefing(
    request: Optional[BriefingRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate weekly intelligence briefing
    
    Creates a comprehensive briefing including:
    - Executive summary
    - Critical alerts
    - Performance snapshot with trends
    - Priority member identification
    - AI-powered recommendations
    - Action items
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    generator = BriefingGenerator(gemini_key)
    
    # Get user's company name as client name
    client_name = current_user.company_name or "Your Health Plan"
    
    # If no request body, get data from database
    if request is None:
        # Count patients
        result = await db.execute(
            select(func.count(Patient.id))
            .where(Patient.user_id == current_user.id)
        )
        total_members = result.scalar() or 0
        
        # Use defaults with actual member count
        request = BriefingRequest(
            client_name=client_name,
            total_members=max(total_members, 1000),
            diabetes_members=int(max(total_members, 1000) * 0.4),
            hypertension_members=int(max(total_members, 1000) * 0.5),
            cholesterol_members=int(max(total_members, 1000) * 0.35)
        )
    else:
        if not request.client_name:
            request.client_name = client_name
    
    # Build PDC data structure
    pdc_data = {
        "measures": {
            "MAD": {
                "adherence_rate": request.diabetes_rate,
                "eligible_members": request.diabetes_members,
                "non_adherent": int(request.diabetes_members * (100 - request.diabetes_rate) / 100)
            },
            "MAH": {
                "adherence_rate": request.hypertension_rate,
                "eligible_members": request.hypertension_members,
                "non_adherent": int(request.hypertension_members * (100 - request.hypertension_rate) / 100)
            },
            "MAC": {
                "adherence_rate": request.cholesterol_rate,
                "eligible_members": request.cholesterol_members,
                "non_adherent": int(request.cholesterol_members * (100 - request.cholesterol_rate) / 100)
            }
        },
        "total_members": request.total_members,
        "overall_adherence": (request.diabetes_rate + request.hypertension_rate + request.cholesterol_rate) / 3
    }
    
    briefing = generator.generate_weekly_briefing(
        client_name=request.client_name,
        pdc_data=pdc_data,
        drug_alerts=request.drug_alerts or [],
        member_count=request.total_members
    )
    
    # Cache the briefing for this user
    _briefing_cache[current_user.id] = briefing
    
    return briefing


@router.post("/generate-html")
async def generate_html_briefing(
    request: BriefingRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate HTML formatted briefing for email delivery
    
    Returns formatted HTML suitable for email clients.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    generator = BriefingGenerator(gemini_key)
    
    # Build PDC data
    pdc_data = {
        "measures": {
            "MAD": {
                "adherence_rate": request.diabetes_rate,
                "eligible_members": request.diabetes_members,
                "non_adherent": int(request.diabetes_members * (100 - request.diabetes_rate) / 100)
            },
            "MAH": {
                "adherence_rate": request.hypertension_rate,
                "eligible_members": request.hypertension_members,
                "non_adherent": int(request.hypertension_members * (100 - request.hypertension_rate) / 100)
            },
            "MAC": {
                "adherence_rate": request.cholesterol_rate,
                "eligible_members": request.cholesterol_members,
                "non_adherent": int(request.cholesterol_members * (100 - request.cholesterol_rate) / 100)
            }
        },
        "total_members": request.total_members,
        "overall_adherence": (request.diabetes_rate + request.hypertension_rate + request.cholesterol_rate) / 3
    }
    
    # Generate briefing
    briefing = generator.generate_weekly_briefing(
        client_name=request.client_name,
        pdc_data=pdc_data,
        drug_alerts=request.drug_alerts or [],
        member_count=request.total_members
    )
    
    # Convert to HTML
    html = generator.generate_html_briefing(briefing)
    
    return Response(content=html, media_type="text/html")


@router.post("/generate-text")
async def generate_text_briefing(
    request: BriefingRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate plain text briefing
    
    Returns plain text suitable for SMS or simple displays.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    generator = BriefingGenerator(gemini_key)
    
    # Build PDC data
    pdc_data = {
        "measures": {
            "MAD": {
                "adherence_rate": request.diabetes_rate,
                "eligible_members": request.diabetes_members,
                "non_adherent": int(request.diabetes_members * (100 - request.diabetes_rate) / 100)
            },
            "MAH": {
                "adherence_rate": request.hypertension_rate,
                "eligible_members": request.hypertension_members,
                "non_adherent": int(request.hypertension_members * (100 - request.hypertension_rate) / 100)
            },
            "MAC": {
                "adherence_rate": request.cholesterol_rate,
                "eligible_members": request.cholesterol_members,
                "non_adherent": int(request.cholesterol_members * (100 - request.cholesterol_rate) / 100)
            }
        },
        "total_members": request.total_members,
        "overall_adherence": (request.diabetes_rate + request.hypertension_rate + request.cholesterol_rate) / 3
    }
    
    # Generate briefing
    briefing = generator.generate_weekly_briefing(
        client_name=request.client_name,
        pdc_data=pdc_data,
        drug_alerts=request.drug_alerts or [],
        member_count=request.total_members
    )
    
    # Convert to text
    text = generator.generate_text_briefing(briefing)
    
    return Response(content=text, media_type="text/plain")


@router.get("/sample")
async def get_sample_briefing(
    client_name: str = Query("Acme Health Plan", description="Client name"),
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate a sample briefing with demo data
    
    Useful for demonstrating the briefing format to prospects.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    generator = BriefingGenerator(gemini_key)
    
    # Sample data
    pdc_data = {
        "measures": {
            "MAD": {"adherence_rate": 76.2, "eligible_members": 4200, "non_adherent": 1000},
            "MAH": {"adherence_rate": 81.3, "eligible_members": 5100, "non_adherent": 955},
            "MAC": {"adherence_rate": 74.5, "eligible_members": 3600, "non_adherent": 918}
        },
        "total_members": 10000,
        "overall_adherence": 77.3
    }
    
    # Sample alerts
    sample_alerts = [
        {
            "title": "FDA Recall: Metformin ER 500mg (Lot #XYZ123)",
            "description": "Extended-release metformin recalled due to NDMA contamination concerns",
            "severity": "critical",
            "affected_count": 847,
            "action": "Identify affected members and coordinate with pharmacies for alternative supply",
            "source": "FDA"
        },
        {
            "title": "Drug Shortage: Lisinopril 10mg",
            "description": "Ongoing supply shortage affecting multiple manufacturers",
            "severity": "high",
            "affected_count": 1247,
            "action": "Contact prescribers for therapeutic alternatives (Losartan available)",
            "source": "FDA Drug Shortage Database"
        }
    ]
    
    briefing = generator.generate_weekly_briefing(
        client_name=client_name,
        pdc_data=pdc_data,
        drug_alerts=sample_alerts,
        member_count=10000
    )
    
    return briefing


@router.get("/sample-html")
async def get_sample_html_briefing(
    client_name: str = Query("Acme Health Plan"),
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate sample HTML briefing for preview
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    generator = BriefingGenerator(gemini_key)
    
    pdc_data = {
        "measures": {
            "MAD": {"adherence_rate": 76.2, "eligible_members": 4200, "non_adherent": 1000},
            "MAH": {"adherence_rate": 81.3, "eligible_members": 5100, "non_adherent": 955},
            "MAC": {"adherence_rate": 74.5, "eligible_members": 3600, "non_adherent": 918}
        },
        "total_members": 10000,
        "overall_adherence": 77.3
    }
    
    sample_alerts = [
        {
            "title": "FDA Recall: Metformin ER 500mg",
            "description": "Extended-release metformin recalled due to NDMA concerns",
            "severity": "critical",
            "affected_count": 847,
            "action": "Coordinate with pharmacies for alternative supply",
            "source": "FDA"
        }
    ]
    
    briefing = generator.generate_weekly_briefing(
        client_name=client_name,
        pdc_data=pdc_data,
        drug_alerts=sample_alerts,
        member_count=10000
    )
    
    html = generator.generate_html_briefing(briefing)
    
    return Response(content=html, media_type="text/html")
