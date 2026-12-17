"""
ProGen Health Adherence Platform - Dashboard Router
Analytics and dashboard endpoints
"""
from typing import List, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, case

from database import get_db
from models import User, Patient, AdherenceAssessment, BatchUpload, InterventionPlan, RiskLevel
from schemas import (
    DashboardStats, 
    RiskTrendData, 
    SegmentAnalytics, 
    GeographicAnalytics
)
from auth import get_current_active_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get overall dashboard statistics
    """
    # Total patients
    total_result = await db.execute(
        select(func.count(Patient.id)).where(Patient.user_id == current_user.id)
    )
    total_patients = total_result.scalar() or 0
    
    # High risk patients
    high_risk_result = await db.execute(
        select(func.count(Patient.id)).where(
            and_(
                Patient.user_id == current_user.id,
                Patient.risk_level == RiskLevel.HIGH
            )
        )
    )
    high_risk_patients = high_risk_result.scalar() or 0
    
    # Critical patients
    critical_result = await db.execute(
        select(func.count(Patient.id)).where(
            and_(
                Patient.user_id == current_user.id,
                Patient.risk_level == RiskLevel.CRITICAL
            )
        )
    )
    critical_patients = critical_result.scalar() or 0
    
    # Average risk score
    avg_score_result = await db.execute(
        select(func.avg(Patient.risk_score)).where(
            and_(
                Patient.user_id == current_user.id,
                Patient.risk_score.isnot(None)
            )
        )
    )
    avg_risk_score = avg_score_result.scalar() or 0.0
    
    # Patients by segment
    segment_result = await db.execute(
        select(Patient.adherence_segment, func.count(Patient.id))
        .where(
            and_(
                Patient.user_id == current_user.id,
                Patient.adherence_segment.isnot(None)
            )
        )
        .group_by(Patient.adherence_segment)
    )
    patients_by_segment = {row[0]: row[1] for row in segment_result.all()}
    
    # Risk distribution
    risk_dist_result = await db.execute(
        select(Patient.risk_level, func.count(Patient.id))
        .where(
            and_(
                Patient.user_id == current_user.id,
                Patient.risk_level.isnot(None)
            )
        )
        .group_by(Patient.risk_level)
    )
    risk_distribution = {row[0].value: row[1] for row in risk_dist_result.all()}
    
    # Recent assessments (last 7 days)
    week_ago = datetime.utcnow() - timedelta(days=7)
    recent_result = await db.execute(
        select(func.count(AdherenceAssessment.id))
        .join(Patient)
        .where(
            and_(
                Patient.user_id == current_user.id,
                AdherenceAssessment.assessment_date >= week_ago
            )
        )
    )
    recent_assessments = recent_result.scalar() or 0
    
    # Pending interventions
    pending_result = await db.execute(
        select(func.count(InterventionPlan.id))
        .join(Patient)
        .where(
            and_(
                Patient.user_id == current_user.id,
                InterventionPlan.status == "pending"
            )
        )
    )
    pending_interventions = pending_result.scalar() or 0
    
    return DashboardStats(
        total_patients=total_patients,
        high_risk_patients=high_risk_patients,
        critical_patients=critical_patients,
        avg_risk_score=round(avg_risk_score, 2),
        patients_by_segment=patients_by_segment,
        risk_distribution=risk_distribution,
        recent_assessments=recent_assessments,
        pending_interventions=pending_interventions
    )


@router.get("/risk-trends")
async def get_risk_trends(
    days: int = Query(30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get risk level trends over time
    """
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Get assessments grouped by date and risk level
    result = await db.execute(
        select(
            func.date(AdherenceAssessment.assessment_date).label('date'),
            AdherenceAssessment.overall_risk_level,
            func.count(AdherenceAssessment.id)
        )
        .join(Patient)
        .where(
            and_(
                Patient.user_id == current_user.id,
                AdherenceAssessment.assessment_date >= start_date
            )
        )
        .group_by(
            func.date(AdherenceAssessment.assessment_date),
            AdherenceAssessment.overall_risk_level
        )
        .order_by(func.date(AdherenceAssessment.assessment_date))
    )
    
    # Process into trend data
    trend_data = {}
    for row in result.all():
        date_str = str(row[0])
        risk_level = row[1]
        count = row[2]
        
        if date_str not in trend_data:
            trend_data[date_str] = {"date": date_str, "critical": 0, "high": 0, "medium": 0, "low": 0}
        
        if risk_level in trend_data[date_str]:
            trend_data[date_str][risk_level] = count
    
    return list(trend_data.values())


@router.get("/segments", response_model=List[SegmentAnalytics])
async def get_segment_analytics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get analytics by adherence segment
    """
    # Get segment stats
    result = await db.execute(
        select(
            Patient.adherence_segment,
            func.count(Patient.id),
            func.avg(Patient.risk_score)
        )
        .where(
            and_(
                Patient.user_id == current_user.id,
                Patient.adherence_segment.isnot(None)
            )
        )
        .group_by(Patient.adherence_segment)
    )
    
    segments = []
    segment_info = {
        "complex_high_risk": {
            "common_risk_factors": ["Multiple chronic conditions", "Low income", "Poor healthcare access"],
            "recommended_interventions": ["Care coordination", "Financial assistance", "Transportation support"]
        },
        "rising_risk": {
            "common_risk_factors": ["Inconsistent medication adherence", "Recent hospitalization", "Care gaps"],
            "recommended_interventions": ["Medication reminders", "Care gap outreach", "Preventive care scheduling"]
        },
        "chronic_care": {
            "common_risk_factors": ["Single chronic condition", "Stable but needs monitoring", "Regular care access"],
            "recommended_interventions": ["Disease management programs", "Regular monitoring", "Patient education"]
        },
        "engaged_well": {
            "common_risk_factors": ["Good adherence", "Preventive care focus", "Low risk indicators"],
            "recommended_interventions": ["Wellness programs", "Preventive screenings", "Health maintenance"]
        }
    }
    
    for row in result.all():
        segment_name = row[0]
        info = segment_info.get(segment_name, {
            "common_risk_factors": [],
            "recommended_interventions": []
        })
        
        segments.append(SegmentAnalytics(
            segment_name=segment_name,
            patient_count=row[1],
            avg_risk_score=round(row[2] or 0, 2),
            common_risk_factors=info["common_risk_factors"],
            recommended_interventions=info["recommended_interventions"]
        ))
    
    return segments


@router.get("/geographic", response_model=List[GeographicAnalytics])
async def get_geographic_analytics(
    limit: int = Query(20, ge=5, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get analytics by geographic area (ZIP code)
    """
    result = await db.execute(
        select(
            Patient.zip_code,
            func.count(Patient.id),
            func.avg(Patient.risk_score)
        )
        .where(Patient.user_id == current_user.id)
        .group_by(Patient.zip_code)
        .order_by(func.count(Patient.id).desc())
        .limit(limit)
    )
    
    geographic_data = []
    for row in result.all():
        avg_score = row[2] or 0.5
        risk_level = "critical" if avg_score >= 0.8 else "high" if avg_score >= 0.6 else "medium" if avg_score >= 0.4 else "low"
        
        # Determine SDOH concerns based on risk level
        sdoh_concerns = []
        if avg_score >= 0.6:
            sdoh_concerns = ["Transportation barriers", "Healthcare access", "Economic factors"]
        elif avg_score >= 0.4:
            sdoh_concerns = ["Some access barriers", "Moderate economic factors"]
        
        geographic_data.append(GeographicAnalytics(
            zip_code=row[0],
            patient_count=row[1],
            avg_risk_score=round(avg_score, 2),
            risk_level=risk_level,
            sdoh_concerns=sdoh_concerns
        ))
    
    return geographic_data


@router.get("/recent-activity")
async def get_recent_activity(
    limit: int = Query(10, ge=5, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get recent platform activity
    """
    activities = []
    
    # Recent assessments
    assessments = await db.execute(
        select(AdherenceAssessment, Patient)
        .join(Patient)
        .where(Patient.user_id == current_user.id)
        .order_by(AdherenceAssessment.assessment_date.desc())
        .limit(limit)
    )
    
    for assessment, patient in assessments.all():
        activities.append({
            "type": "assessment",
            "timestamp": assessment.assessment_date.isoformat(),
            "description": f"Risk assessment for {patient.first_name} {patient.last_name}",
            "details": {
                "patient_id": patient.id,
                "risk_level": assessment.overall_risk_level,
                "risk_score": assessment.risk_score
            }
        })
    
    # Recent batch uploads
    uploads = await db.execute(
        select(BatchUpload)
        .where(BatchUpload.user_id == current_user.id)
        .order_by(BatchUpload.created_at.desc())
        .limit(5)
    )
    
    for upload in uploads.scalars().all():
        activities.append({
            "type": "batch_upload",
            "timestamp": upload.created_at.isoformat(),
            "description": f"Batch upload: {upload.filename}",
            "details": {
                "batch_id": upload.id,
                "total_records": upload.total_records,
                "status": upload.status.value
            }
        })
    
    # Sort by timestamp
    activities.sort(key=lambda x: x["timestamp"], reverse=True)
    
    return activities[:limit]
