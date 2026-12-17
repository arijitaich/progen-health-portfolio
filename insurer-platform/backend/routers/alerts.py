"""
ProGen Health Adherence Platform - Alerts Router
Alert management endpoints
"""
from typing import List, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, update

from database import get_db
from models import User, Patient, AdherenceAssessment, Alert, RiskLevel
from schemas import AlertResponse, AlertSettings
from auth import get_current_active_user

router = APIRouter(prefix="/api/alerts", tags=["Alerts"])


@router.get("/", response_model=List[AlertResponse])
async def get_alerts(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get all alerts for the current user
    """
    query = select(Alert).where(Alert.user_id == current_user.id)
    
    if unread_only:
        query = query.where(Alert.is_read == False)
    
    query = query.order_by(Alert.created_at.desc()).limit(limit)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    return alerts


@router.get("/count")
async def get_alert_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get count of unread alerts
    """
    result = await db.execute(
        select(func.count(Alert.id)).where(
            and_(
                Alert.user_id == current_user.id,
                Alert.is_read == False
            )
        )
    )
    count = result.scalar() or 0
    
    return {"unread_count": count}


@router.put("/{alert_id}/read")
async def mark_alert_read(
    alert_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Mark an alert as read
    """
    result = await db.execute(
        select(Alert).where(
            and_(Alert.id == alert_id, Alert.user_id == current_user.id)
        )
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found"
        )
    
    alert.is_read = True
    await db.commit()
    
    return {"message": "Alert marked as read"}


@router.put("/read-all")
async def mark_all_alerts_read(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Mark all alerts as read
    """
    await db.execute(
        update(Alert)
        .where(
            and_(
                Alert.user_id == current_user.id,
                Alert.is_read == False
            )
        )
        .values(is_read=True)
    )
    await db.commit()
    
    return {"message": "All alerts marked as read"}


@router.delete("/{alert_id}")
async def delete_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Delete an alert
    """
    result = await db.execute(
        select(Alert).where(
            and_(Alert.id == alert_id, Alert.user_id == current_user.id)
        )
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found"
        )
    
    await db.delete(alert)
    await db.commit()
    
    return {"message": "Alert deleted"}


@router.post("/check-risks")
async def check_and_generate_alerts(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Check for high-risk patients and generate alerts
    """
    alerts_created = 0
    
    # Check for critical risk patients without recent alerts
    critical_patients = await db.execute(
        select(Patient).where(
            and_(
                Patient.user_id == current_user.id,
                Patient.risk_level == RiskLevel.CRITICAL
            )
        )
    )
    
    for patient in critical_patients.scalars().all():
        # Check if alert already exists for this patient today
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        existing = await db.execute(
            select(Alert).where(
                and_(
                    Alert.user_id == current_user.id,
                    Alert.patient_id == patient.id,
                    Alert.alert_type == "critical_risk",
                    Alert.created_at >= today_start
                )
            )
        )
        
        if not existing.scalar_one_or_none():
            alert = Alert(
                user_id=current_user.id,
                patient_id=patient.id,
                alert_type="critical_risk",
                severity="critical",
                message=f"Critical risk alert: {patient.first_name} {patient.last_name} (Risk Score: {patient.risk_score:.2f})",
                details={
                    "patient_name": f"{patient.first_name} {patient.last_name}",
                    "risk_score": patient.risk_score,
                    "zip_code": patient.zip_code,
                    "segment": patient.adherence_segment
                }
            )
            db.add(alert)
            alerts_created += 1
    
    # Check for patients with high care gap counts
    high_gap_assessments = await db.execute(
        select(AdherenceAssessment, Patient)
        .join(Patient)
        .where(
            and_(
                Patient.user_id == current_user.id,
                AdherenceAssessment.care_gap_count >= 3
            )
        )
        .order_by(AdherenceAssessment.assessment_date.desc())
    )
    
    seen_patients = set()
    for assessment, patient in high_gap_assessments.all():
        if patient.id in seen_patients:
            continue
        seen_patients.add(patient.id)
        
        # Check for existing alert
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        existing = await db.execute(
            select(Alert).where(
                and_(
                    Alert.user_id == current_user.id,
                    Alert.patient_id == patient.id,
                    Alert.alert_type == "care_gap",
                    Alert.created_at >= today_start
                )
            )
        )
        
        if not existing.scalar_one_or_none():
            alert = Alert(
                user_id=current_user.id,
                patient_id=patient.id,
                alert_type="care_gap",
                severity="high",
                message=f"High care gaps: {patient.first_name} {patient.last_name} has {assessment.care_gap_count} identified care gaps",
                details={
                    "patient_name": f"{patient.first_name} {patient.last_name}",
                    "care_gap_count": assessment.care_gap_count,
                    "recommendations": assessment.recommendations[:3] if assessment.recommendations else []
                }
            )
            db.add(alert)
            alerts_created += 1
    
    await db.commit()
    
    return {
        "message": f"Generated {alerts_created} new alerts",
        "alerts_created": alerts_created
    }


@router.get("/summary")
async def get_alert_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get summary of alerts by type and severity
    """
    # By type
    type_result = await db.execute(
        select(Alert.alert_type, func.count(Alert.id))
        .where(Alert.user_id == current_user.id)
        .group_by(Alert.alert_type)
    )
    by_type = {row[0]: row[1] for row in type_result.all()}
    
    # By severity
    severity_result = await db.execute(
        select(Alert.severity, func.count(Alert.id))
        .where(Alert.user_id == current_user.id)
        .group_by(Alert.severity)
    )
    by_severity = {row[0]: row[1] for row in severity_result.all()}
    
    # Unread count
    unread_result = await db.execute(
        select(func.count(Alert.id)).where(
            and_(
                Alert.user_id == current_user.id,
                Alert.is_read == False
            )
        )
    )
    unread = unread_result.scalar() or 0
    
    # Recent alerts (last 24 hours)
    day_ago = datetime.utcnow() - timedelta(hours=24)
    recent_result = await db.execute(
        select(func.count(Alert.id)).where(
            and_(
                Alert.user_id == current_user.id,
                Alert.created_at >= day_ago
            )
        )
    )
    recent = recent_result.scalar() or 0
    
    return {
        "by_type": by_type,
        "by_severity": by_severity,
        "unread_count": unread,
        "alerts_last_24h": recent
    }
