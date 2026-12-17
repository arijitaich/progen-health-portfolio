"""
ProGen Health Adherence Platform - Benchmarks Router
Industry Intelligence API endpoints
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
import os

from database import get_db
from models import User
from auth import get_current_active_user

# Import services
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services.benchmark_service import BenchmarkService, get_benchmark_service

router = APIRouter(prefix="/api/benchmarks", tags=["Benchmarks & Intelligence"])


# ========== REQUEST/RESPONSE SCHEMAS ==========

class BenchmarkCompareRequest(BaseModel):
    """Request to compare client metrics to benchmarks"""
    diabetes_pdc: Optional[float] = Field(None, ge=0, le=100, description="Diabetes medication adherence rate")
    hypertension_pdc: Optional[float] = Field(None, ge=0, le=100, description="Hypertension medication adherence rate")
    cholesterol_pdc: Optional[float] = Field(None, ge=0, le=100, description="Cholesterol medication adherence rate")
    plan_type: str = Field("Commercial", description="Plan type: Medicare Advantage, Medicaid, Commercial")
    state: str = Field("CA", description="Two-letter state code")
    member_count: int = Field(10000, ge=1, description="Total member count")


class StarThresholdResponse(BaseModel):
    """Stars threshold response"""
    year: int
    source: str
    thresholds: dict
    bonus_impact: dict
    measure_weights: dict
    notes: str


# ========== ENDPOINTS ==========

@router.get("/national")
async def get_national_benchmarks(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get national HEDIS medication adherence benchmarks
    
    Returns current national benchmarks for MAD, MAH, and MAC measures
    including percentiles and CMS Stars thresholds.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    benchmarks = await service.get_national_benchmarks()
    return benchmarks


@router.get("/state/{state_code}")
async def get_state_benchmarks(
    state_code: str,
    current_user: User = Depends(get_current_active_user)
):
    """
    Get state-specific medication adherence benchmarks
    
    Returns benchmarks adjusted for state-level performance variations.
    Includes AI-enhanced insights when available.
    """
    if len(state_code) != 2:
        raise HTTPException(status_code=400, detail="State code must be 2 letters")
    
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    benchmarks = await service.get_state_benchmarks(state_code.upper())
    return benchmarks


@router.get("/plan-type/{plan_type}")
async def get_plan_type_benchmarks(
    plan_type: str,
    current_user: User = Depends(get_current_active_user)
):
    """
    Get benchmarks by plan type
    
    Plan types: "Medicare Advantage", "Medicaid", "Commercial"
    Returns typical performance and key challenges for the plan type.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    benchmarks = await service.get_plan_type_benchmarks(plan_type)
    return benchmarks


@router.post("/compare")
async def compare_to_benchmarks(
    request: BenchmarkCompareRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Compare client performance to industry benchmarks
    
    THE MONEY FEATURE: Provides comprehensive gap analysis with:
    - National, state, and plan type comparisons
    - CMS Stars gap analysis
    - Members to convert calculations
    - Actionable recommendations
    - ProGen network comparison (exclusive data)
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    # Build metrics dict
    client_metrics = {}
    if request.diabetes_pdc is not None:
        client_metrics["diabetes_pdc"] = request.diabetes_pdc
    if request.hypertension_pdc is not None:
        client_metrics["hypertension_pdc"] = request.hypertension_pdc
    if request.cholesterol_pdc is not None:
        client_metrics["cholesterol_pdc"] = request.cholesterol_pdc
    
    if not client_metrics:
        raise HTTPException(status_code=400, detail="At least one PDC metric is required")
    
    result = await service.compare_to_benchmarks(
        client_metrics=client_metrics,
        plan_type=request.plan_type,
        state=request.state,
        member_count=request.member_count
    )
    
    return result


@router.get("/stars-thresholds")
async def get_stars_thresholds(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get current CMS Stars rating thresholds
    
    Returns 2025 cut points for medication adherence measures
    including bonus payment information.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    thresholds = await service.get_stars_thresholds()
    return thresholds


@router.get("/intervention-effectiveness")
async def get_intervention_effectiveness(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get intervention effectiveness benchmarks
    
    Returns expected response rates and PDC lift for different
    intervention types, helping prioritize outreach strategies.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    effectiveness = await service.get_intervention_effectiveness()
    return effectiveness


@router.get("/quick-analysis")
async def quick_benchmark_analysis(
    diabetes_pdc: float = Query(78, ge=0, le=100),
    hypertension_pdc: float = Query(80, ge=0, le=100),
    cholesterol_pdc: float = Query(76, ge=0, le=100),
    member_count: int = Query(10000, ge=1),
    current_user: User = Depends(get_current_active_user)
):
    """
    Quick benchmark analysis (GET endpoint for easy testing)
    
    Returns a simplified gap analysis against national benchmarks.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    service = get_benchmark_service(gemini_key)
    
    result = await service.compare_to_benchmarks(
        client_metrics={
            "diabetes_pdc": diabetes_pdc,
            "hypertension_pdc": hypertension_pdc,
            "cholesterol_pdc": cholesterol_pdc
        },
        plan_type="Commercial",
        state="CA",
        member_count=member_count
    )
    
    # Simplified response for quick analysis
    return {
        "your_metrics": {
            "diabetes": diabetes_pdc,
            "hypertension": hypertension_pdc,
            "cholesterol": cholesterol_pdc
        },
        "vs_national": {
            measure: {
                "gap": data.get("gap_vs_national"),
                "status": data.get("status"),
                "current_stars": data.get("current_star_rating"),
                "gap_to_4_star": data.get("gap_to_4_star")
            }
            for measure, data in result.get("gap_analysis", {}).items()
        },
        "total_members_to_convert": result.get("overall_assessment", {}).get("total_members_to_convert", 0),
        "stars_potential": result.get("overall_assessment", {}).get("stars_impact_potential", "")
    }
