"""
ProGen Health Adherence Platform - Stars Router  
HEDIS/Stars optimization and tracking endpoints
"""
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
import os

from database import get_db
from models import User
from auth import get_current_active_user

# Import services
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services.stars_optimizer import StarsOptimizer
from services.roi_calculator import ROICalculator

router = APIRouter(prefix="/api/stars", tags=["HEDIS/Stars Optimization"])


# ========== REQUEST/RESPONSE SCHEMAS ==========

class MeasurePerformanceRequest(BaseModel):
    """Request for measure performance analysis"""
    diabetes_rate: float = Field(..., ge=0, le=100, description="Diabetes PDC rate")
    diabetes_members: int = Field(..., ge=0, description="Diabetes eligible members")
    hypertension_rate: float = Field(..., ge=0, le=100, description="Hypertension PDC rate")
    hypertension_members: int = Field(..., ge=0, description="Hypertension eligible members")
    cholesterol_rate: float = Field(..., ge=0, le=100, description="Cholesterol PDC rate")
    cholesterol_members: int = Field(..., ge=0, description="Cholesterol eligible members")


class ImprovementPlanRequest(BaseModel):
    """Request for improvement plan"""
    target_stars: float = Field(4.0, ge=1, le=5, description="Target Stars rating")
    budget: float = Field(500000, ge=0, description="Available budget for interventions")


class SimulationRequest(BaseModel):
    """Request for intervention simulation"""
    measure_code: str = Field(..., description="MAD, MAH, or MAC")
    current_rate: float = Field(..., ge=0, le=100)
    eligible_members: int = Field(..., ge=0)
    intervention_type: str = Field("sms_reminder", description="Type of intervention")
    target_members: int = Field(..., ge=0, description="Members to target")


class ROICalculationRequest(BaseModel):
    """Request for ROI calculation"""
    diabetes_conversions: int = Field(0, ge=0, description="Diabetes members to convert")
    hypertension_conversions: int = Field(0, ge=0, description="Hypertension members to convert")
    cholesterol_conversions: int = Field(0, ge=0, description="Cholesterol members to convert")
    program_cost: float = Field(500000, ge=0, description="Annual program cost")
    intervention_cost_per_member: float = Field(50, ge=0, description="Cost per member intervention")


# ========== ENDPOINTS ==========

@router.post("/analyze")
async def analyze_measure_performance(
    request: MeasurePerformanceRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Comprehensive analysis of all medication adherence measures
    
    Returns:
    - Current star ratings for each measure
    - Gaps to 4-star and 5-star thresholds
    - Members needed to convert
    - Prioritized improvement recommendations
    - Potential Stars impact
    """
    optimizer = StarsOptimizer()
    
    analysis = optimizer.analyze_all_measures(
        diabetes_rate=request.diabetes_rate,
        diabetes_members=request.diabetes_members,
        hypertension_rate=request.hypertension_rate,
        hypertension_members=request.hypertension_members,
        cholesterol_rate=request.cholesterol_rate,
        cholesterol_members=request.cholesterol_members
    )
    
    return analysis


@router.post("/improvement-plan")
async def create_improvement_plan(
    performance: MeasurePerformanceRequest,
    plan_request: ImprovementPlanRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Create phased improvement plan to reach target Stars rating
    
    Returns:
    - Gap analysis for measures below target
    - Phased intervention plan with timelines
    - Expected impact and ROI
    - KPIs for tracking progress
    """
    optimizer = StarsOptimizer()
    
    # First analyze current performance
    analysis = optimizer.analyze_all_measures(
        diabetes_rate=performance.diabetes_rate,
        diabetes_members=performance.diabetes_members,
        hypertension_rate=performance.hypertension_rate,
        hypertension_members=performance.hypertension_members,
        cholesterol_rate=performance.cholesterol_rate,
        cholesterol_members=performance.cholesterol_members
    )
    
    # Create improvement plan
    plan = optimizer.create_improvement_plan(
        measures_analysis=analysis,
        target_overall_stars=plan_request.target_stars,
        budget=plan_request.budget
    )
    
    return plan


@router.post("/simulate-intervention")
async def simulate_intervention(
    request: SimulationRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Simulate the impact of an intervention on a measure
    
    Intervention types:
    - sms_reminder: SMS text reminders
    - pharmacist_call: Pharmacist outreach calls
    - mail_order: Mail order pharmacy conversion
    - pap_enrollment: Patient assistance program
    - med_sync: Medication synchronization
    - 90_day_supply: 90-day supply conversion
    """
    if request.measure_code not in ["MAD", "MAH", "MAC"]:
        raise HTTPException(status_code=400, detail="Invalid measure code. Use MAD, MAH, or MAC.")
    
    optimizer = StarsOptimizer()
    
    result = optimizer.simulate_improvement(
        measure_code=request.measure_code,
        current_rate=request.current_rate,
        eligible_members=request.eligible_members,
        intervention_type=request.intervention_type,
        target_members=request.target_members
    )
    
    return result


@router.post("/calculate-roi")
async def calculate_roi(
    request: ROICalculationRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Calculate comprehensive ROI from adherence improvements
    
    Returns:
    - Medical cost savings by condition
    - Events prevented (hospitalizations, ER visits, etc.)
    - Net ROI and payback period
    - Stars bonus impact
    """
    calculator = ROICalculator()
    
    roi = calculator.calculate_comprehensive_roi(
        diabetes_members_converted=request.diabetes_conversions,
        hypertension_members_converted=request.hypertension_conversions,
        cholesterol_members_converted=request.cholesterol_conversions,
        program_cost=request.program_cost,
        intervention_cost_per_member=request.intervention_cost_per_member
    )
    
    return roi


@router.get("/quick-roi")
async def quick_roi_calculation(
    members_converted: int = Query(500, ge=0, description="Total members to convert"),
    program_cost: float = Query(500000, ge=0, description="Annual program cost"),
    current_user: User = Depends(get_current_active_user)
):
    """
    Quick ROI calculation (GET endpoint for easy testing)
    
    Assumes even split across conditions.
    """
    calculator = ROICalculator()
    
    per_condition = members_converted // 3
    
    roi = calculator.calculate_comprehensive_roi(
        diabetes_members_converted=per_condition,
        hypertension_members_converted=per_condition,
        cholesterol_members_converted=per_condition,
        program_cost=program_cost
    )
    
    # Simplified response
    return {
        "members_converted": members_converted,
        "program_cost": program_cost,
        "total_savings": roi["summary"]["total_medical_savings"],
        "net_savings": roi["summary"]["net_savings"],
        "roi_percentage": roi["summary"]["roi_percentage"],
        "roi_multiple": roi["summary"]["roi_multiple"],
        "profitable": roi["summary"]["profitable"],
        "events_prevented": {
            "hospitalizations": sum(
                c["events_prevented"].get("hospitalizations", 0)
                for c in roi["by_condition"].values()
                if c
            ),
            "er_visits": sum(
                c["events_prevented"].get("er_visits", 0)
                for c in roi["by_condition"].values()
                if c
            )
        }
    }


@router.get("/project-scenarios")
async def project_savings_scenarios(
    total_members: int = Query(10000, ge=1),
    current_rate: float = Query(76, ge=0, le=100),
    current_user: User = Depends(get_current_active_user)
):
    """
    Project savings under different improvement scenarios
    
    Shows potential savings at different adherence rate targets.
    """
    calculator = ROICalculator()
    
    scenarios = calculator.project_savings_scenarios(
        total_members=total_members,
        current_adherence_rate=current_rate,
        target_adherence_rates=[80, 82, 85, 88, 90]
    )
    
    return scenarios


@router.get("/stars-bonus-value")
async def calculate_stars_bonus(
    total_members: int = Query(10000, ge=1),
    current_stars: float = Query(3.5, ge=1, le=5),
    projected_stars: float = Query(4.0, ge=1, le=5),
    current_user: User = Depends(get_current_active_user)
):
    """
    Calculate the value of Stars rating improvement
    
    Shows the financial impact of improving Stars ratings,
    including CMS quality bonus payments.
    """
    calculator = ROICalculator()
    
    bonus = calculator.calculate_stars_bonus_value(
        total_members=total_members,
        current_stars=current_stars,
        projected_stars=projected_stars
    )
    
    return bonus


@router.get("/measure/{measure_code}")
async def analyze_single_measure(
    measure_code: str,
    current_rate: float = Query(..., ge=0, le=100),
    eligible_members: int = Query(..., ge=1),
    current_user: User = Depends(get_current_active_user)
):
    """
    Analyze a single medication adherence measure
    
    Measure codes: MAD (Diabetes), MAH (Hypertension), MAC (Cholesterol)
    """
    if measure_code not in ["MAD", "MAH", "MAC"]:
        raise HTTPException(status_code=400, detail="Invalid measure code")
    
    optimizer = StarsOptimizer()
    
    analysis = optimizer.analyze_measure_performance(
        measure_code=measure_code,
        current_rate=current_rate,
        eligible_members=eligible_members
    )
    
    return analysis


@router.get("/cut-points")
async def get_stars_cut_points(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get CMS Stars cut points for medication adherence measures
    
    Returns 2025 thresholds for 1-5 star ratings.
    """
    optimizer = StarsOptimizer()
    
    return {
        "year": 2025,
        "measures": optimizer.STARS_CUT_POINTS,
        "trends": optimizer.CUT_POINT_TRENDS,
        "notes": {
            "weight": "All medication adherence measures are triple-weighted in CMS Stars",
            "threshold_changes": "Cut points typically increase 1-2% annually",
            "adherence_definition": "PDC >= 80% is considered adherent"
        }
    }
