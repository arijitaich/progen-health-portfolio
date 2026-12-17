"""
ProGen Health Adherence Platform - Reports Router
Report generation endpoints
"""
from typing import Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
import io
import csv
import uuid

from database import get_db
from models import User, Patient, AdherenceAssessment, RiskLevel
from schemas import ReportRequest, ReportResponse
from auth import get_current_active_user

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.post("/generate", response_model=ReportResponse)
async def generate_report(
    request: ReportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Generate a custom report based on specified parameters
    """
    report_id = str(uuid.uuid4())[:8]
    
    # Default date range
    date_to = request.date_to or datetime.utcnow()
    date_from = request.date_from or (date_to - timedelta(days=30))
    
    if request.report_type == "risk_summary":
        data = await generate_risk_summary_report(db, current_user.id, date_from, date_to)
        summary = f"Risk summary report for {data['total_patients']} patients"
        
    elif request.report_type == "segment_analysis":
        data = await generate_segment_analysis_report(db, current_user.id, date_from, date_to)
        summary = f"Segment analysis across {len(data['segments'])} segments"
        
    elif request.report_type == "geographic":
        data = await generate_geographic_report(db, current_user.id, date_from, date_to)
        summary = f"Geographic analysis across {len(data['zip_codes'])} ZIP codes"
        
    elif request.report_type == "intervention_effectiveness":
        data = await generate_intervention_report(db, current_user.id, date_from, date_to)
        summary = f"Intervention effectiveness analysis"
    
    elif request.report_type == "county_rollup":
        data = await generate_county_rollup_report(db, current_user.id, date_from, date_to)
        summary = f"County-level rollup report across {len(data['counties'])} counties"
        
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown report type: {request.report_type}"
        )
    
    return ReportResponse(
        report_id=report_id,
        report_type=request.report_type,
        generated_at=datetime.utcnow(),
        data=data,
        summary=summary
    )


async def generate_risk_summary_report(db: AsyncSession, user_id: int, date_from: datetime, date_to: datetime) -> dict:
    """Generate risk summary report"""
    # Total patients
    total_result = await db.execute(
        select(func.count(Patient.id)).where(Patient.user_id == user_id)
    )
    total_patients = total_result.scalar() or 0
    
    # Risk distribution
    risk_result = await db.execute(
        select(Patient.risk_level, func.count(Patient.id))
        .where(
            and_(
                Patient.user_id == user_id,
                Patient.risk_level.isnot(None)
            )
        )
        .group_by(Patient.risk_level)
    )
    risk_distribution = {row[0].value: row[1] for row in risk_result.all()}
    
    # Average scores
    avg_result = await db.execute(
        select(
            func.avg(Patient.risk_score),
            func.min(Patient.risk_score),
            func.max(Patient.risk_score)
        )
        .where(
            and_(
                Patient.user_id == user_id,
                Patient.risk_score.isnot(None)
            )
        )
    )
    avg_row = avg_result.one()
    
    # Assessments in period
    assessments_result = await db.execute(
        select(func.count(AdherenceAssessment.id))
        .join(Patient)
        .where(
            and_(
                Patient.user_id == user_id,
                AdherenceAssessment.assessment_date >= date_from,
                AdherenceAssessment.assessment_date <= date_to
            )
        )
    )
    assessments_count = assessments_result.scalar() or 0
    
    # Top risk factors
    risk_factors_result = await db.execute(
        select(AdherenceAssessment.sdoh_risk_factors)
        .join(Patient)
        .where(
            and_(
                Patient.user_id == user_id,
                AdherenceAssessment.assessment_date >= date_from,
                AdherenceAssessment.assessment_date <= date_to
            )
        )
        .limit(100)
    )
    
    factor_counts = {}
    for row in risk_factors_result.all():
        if row[0]:
            for factor in row[0]:
                factor_counts[factor] = factor_counts.get(factor, 0) + 1
    
    top_risk_factors = sorted(factor_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    
    return {
        "total_patients": total_patients,
        "risk_distribution": risk_distribution,
        "average_risk_score": round(avg_row[0] or 0, 3),
        "min_risk_score": round(avg_row[1] or 0, 3),
        "max_risk_score": round(avg_row[2] or 0, 3),
        "assessments_in_period": assessments_count,
        "top_risk_factors": [{"factor": f[0], "count": f[1]} for f in top_risk_factors],
        "date_range": {
            "from": date_from.isoformat(),
            "to": date_to.isoformat()
        }
    }


async def generate_segment_analysis_report(db: AsyncSession, user_id: int, date_from: datetime, date_to: datetime) -> dict:
    """Generate segment analysis report"""
    result = await db.execute(
        select(
            Patient.adherence_segment,
            func.count(Patient.id),
            func.avg(Patient.risk_score),
            func.count(Patient.id).filter(Patient.risk_level == RiskLevel.CRITICAL),
            func.count(Patient.id).filter(Patient.risk_level == RiskLevel.HIGH)
        )
        .where(
            and_(
                Patient.user_id == user_id,
                Patient.adherence_segment.isnot(None)
            )
        )
        .group_by(Patient.adherence_segment)
    )
    
    segments = []
    for row in result.all():
        segments.append({
            "segment": row[0],
            "patient_count": row[1],
            "avg_risk_score": round(row[2] or 0, 3),
            "critical_count": row[3],
            "high_risk_count": row[4],
            "intervention_priority": "high" if row[3] > 0 else "medium" if row[4] > 0 else "low"
        })
    
    return {
        "segments": segments,
        "total_segments": len(segments),
        "date_range": {
            "from": date_from.isoformat(),
            "to": date_to.isoformat()
        }
    }


async def generate_geographic_report(db: AsyncSession, user_id: int, date_from: datetime, date_to: datetime) -> dict:
    """Generate geographic report"""
    result = await db.execute(
        select(
            Patient.zip_code,
            func.count(Patient.id),
            func.avg(Patient.risk_score),
            func.count(Patient.id).filter(Patient.risk_level.in_([RiskLevel.CRITICAL, RiskLevel.HIGH]))
        )
        .where(Patient.user_id == user_id)
        .group_by(Patient.zip_code)
        .order_by(func.avg(Patient.risk_score).desc())
        .limit(50)
    )
    
    zip_codes = []
    for row in result.all():
        avg_score = row[2] or 0.5
        zip_codes.append({
            "zip_code": row[0],
            "patient_count": row[1],
            "avg_risk_score": round(avg_score, 3),
            "high_risk_count": row[3],
            "priority": "critical" if avg_score >= 0.8 else "high" if avg_score >= 0.6 else "medium" if avg_score >= 0.4 else "low"
        })
    
    return {
        "zip_codes": zip_codes,
        "total_zip_codes": len(zip_codes),
        "highest_risk_area": zip_codes[0] if zip_codes else None,
        "date_range": {
            "from": date_from.isoformat(),
            "to": date_to.isoformat()
        }
    }


async def generate_county_rollup_report(db: AsyncSession, user_id: int, date_from: datetime, date_to: datetime) -> dict:
    """
    Generate county-level rollup report with Census data integration.
    Aggregates patient data by county using ZIP-county mapping and enhances with
    poverty, insurance, and vulnerability metrics from Census tables.
    """
    import sqlite3
    
    # Get patient data grouped by ZIP
    result = await db.execute(
        select(
            Patient.zip_code,
            func.count(Patient.id).label('patient_count'),
            func.avg(Patient.risk_score).label('avg_risk'),
            func.count(Patient.id).filter(Patient.risk_level.in_([RiskLevel.CRITICAL, RiskLevel.HIGH])).label('high_risk_count')
        )
        .where(Patient.user_id == user_id)
        .group_by(Patient.zip_code)
    )
    
    zip_patient_data = {row[0]: {
        "patient_count": row[1],
        "avg_risk": float(row[2]) if row[2] else 0,
        "high_risk_count": row[3]
    } for row in result.all()}
    
    # Use raw sqlite3 to query Census data (since we need join across multiple tables)
    conn = sqlite3.connect('./progen_adherence.db')
    cursor = conn.cursor()
    
    try:
        # Get county-level Census data for all relevant ZIPs
        zip_codes = list(zip_patient_data.keys())
        if not zip_codes:
            return {
                "counties": [],
                "total_counties": 0,
                "summary": {},
                "date_range": {"from": date_from.isoformat(), "to": date_to.isoformat()}
            }
        
        placeholders = ','.join(['?' for _ in zip_codes])
        
        cursor.execute(f"""
            SELECT 
                m.state_fips || '-' || m.county_fips as county_id,
                m.county_name,
                m.state_name,
                m.state_fips,
                m.county_fips,
                GROUP_CONCAT(m.zip_code) as zip_codes,
                COUNT(m.zip_code) as zip_count,
                AVG(a.total_population) as avg_zip_population,
                AVG(a.poverty_rate_pct) as avg_poverty_rate,
                AVG(a.median_household_income) as avg_median_income,
                MAX(s.uninsured_percentage) as county_uninsured_pct,
                MAX(p.poverty_rate_pct) as county_poverty_rate,
                MAX(c.vulnerability_score) as county_vulnerability,
                MAX(c.risk_level) as county_risk_level,
                AVG(g.area / 1000000.0) as avg_area_sq_km
            FROM zip_county_mapping m
            LEFT JOIN census_acs_data a ON m.zip_code = a.zip_code
            LEFT JOIN census_sahie_data s ON m.state_fips = s.state_fips AND m.county_fips = s.county_fips
            LEFT JOIN census_saipe_data p ON m.state_fips = p.state_fips AND m.county_fips = p.county_fips
            LEFT JOIN census_cre_data c ON m.state_fips = c.state_fips AND m.county_fips = c.county_fips
            LEFT JOIN zip_code_geometry g ON m.zip_code = g.postcode
            WHERE m.zip_code IN ({placeholders})
            GROUP BY m.state_fips, m.county_fips, m.county_name, m.state_name
            ORDER BY county_vulnerability DESC
        """, zip_codes)
        
        counties = []
        total_patients = 0
        total_high_risk = 0
        
        for row in cursor.fetchall():
            county_id, county_name, state_name, state_fips, county_fips, zip_list, zip_count, avg_pop, avg_pov, avg_income, uninsured, county_pov, vulnerability, risk_level, avg_area = row
            
            # Aggregate patient data for this county
            county_zips = zip_list.split(',') if zip_list else []
            county_patients = sum(zip_patient_data.get(z, {}).get("patient_count", 0) for z in county_zips)
            county_high_risk = sum(zip_patient_data.get(z, {}).get("high_risk_count", 0) for z in county_zips)
            county_avg_risk = 0
            if county_patients > 0:
                weighted_risk = sum(
                    zip_patient_data.get(z, {}).get("avg_risk", 0) * zip_patient_data.get(z, {}).get("patient_count", 0)
                    for z in county_zips
                )
                county_avg_risk = weighted_risk / county_patients
            
            total_patients += county_patients
            total_high_risk += county_high_risk
            
            # Calculate rural score for county (average of ZIPs)
            rural_score = None
            if avg_pop and avg_area and avg_pop > 0 and avg_area > 0:
                density = avg_pop / avg_area
                if density > 1000:
                    rural_score = max(0, 20 - (density - 1000) / 500 * 20)
                elif density > 100:
                    rural_score = 20 + (1000 - density) / 900 * 20
                elif density > 10:
                    rural_score = 40 + (100 - density) / 90 * 30
                else:
                    rural_score = 70 + min(30, (10 - density) / 10 * 30)
            
            counties.append({
                "county_id": county_id,
                "county_name": county_name,
                "state_name": state_name,
                "state_fips": state_fips,
                "county_fips": county_fips,
                "zip_codes": county_zips,
                "zip_count": zip_count,
                "patient_count": county_patients,
                "high_risk_count": county_high_risk,
                "high_risk_pct": round(county_high_risk / county_patients * 100, 1) if county_patients > 0 else 0,
                "avg_risk_score": round(county_avg_risk, 3),
                "census_metrics": {
                    "avg_population": int(avg_pop) if avg_pop else 0,
                    "avg_poverty_rate": round(avg_pov, 1) if avg_pov else 0,
                    "avg_median_income": int(avg_income) if avg_income else 0,
                    "county_uninsured_pct": round(uninsured, 1) if uninsured else 0,
                    "county_poverty_rate": round(county_pov, 1) if county_pov else 0,
                    "vulnerability_score": round(vulnerability, 3) if vulnerability else 0,
                    "risk_level": risk_level or "unknown",
                    "rural_isolation_score": round(rural_score, 1) if rural_score else None
                },
                "priority": "critical" if (vulnerability and vulnerability >= 0.6) or county_high_risk > 5 else
                           "high" if (vulnerability and vulnerability >= 0.4) or county_high_risk > 2 else
                           "medium" if (vulnerability and vulnerability >= 0.3) or county_high_risk > 0 else "low"
            })
        
        # Sort by patient count then vulnerability
        counties.sort(key=lambda x: (-x["patient_count"], -x["census_metrics"]["vulnerability_score"]))
        
        return {
            "counties": counties,
            "total_counties": len(counties),
            "summary": {
                "total_patients": total_patients,
                "total_high_risk": total_high_risk,
                "high_risk_rate": round(total_high_risk / total_patients * 100, 1) if total_patients > 0 else 0,
                "avg_vulnerability": round(sum(c["census_metrics"]["vulnerability_score"] for c in counties) / len(counties), 3) if counties else 0,
                "highest_vulnerability_county": counties[0]["county_name"] if counties else None,
                "most_patients_county": max(counties, key=lambda x: x["patient_count"])["county_name"] if counties else None
            },
            "date_range": {
                "from": date_from.isoformat(),
                "to": date_to.isoformat()
            }
        }
    
    finally:
        conn.close()


async def generate_intervention_report(db: AsyncSession, user_id: int, date_from: datetime, date_to: datetime) -> dict:
    """Generate intervention effectiveness report"""
    # Get patients with multiple assessments to track improvement
    result = await db.execute(
        select(
            Patient.id,
            func.count(AdherenceAssessment.id).label('assessment_count')
        )
        .join(AdherenceAssessment)
        .where(Patient.user_id == user_id)
        .group_by(Patient.id)
        .having(func.count(AdherenceAssessment.id) > 1)
    )
    
    patients_with_multiple = result.all()
    
    improvements = 0
    no_change = 0
    worsened = 0
    
    for patient_row in patients_with_multiple:
        # Get first and last assessment for each patient
        assessments_result = await db.execute(
            select(AdherenceAssessment.risk_score)
            .where(AdherenceAssessment.patient_id == patient_row[0])
            .order_by(AdherenceAssessment.assessment_date)
        )
        scores = [r[0] for r in assessments_result.all() if r[0] is not None]
        
        if len(scores) >= 2:
            if scores[-1] < scores[0]:
                improvements += 1
            elif scores[-1] > scores[0]:
                worsened += 1
            else:
                no_change += 1
    
    total_tracked = improvements + no_change + worsened
    
    return {
        "patients_tracked": total_tracked,
        "improvements": improvements,
        "improvement_rate": round(improvements / total_tracked * 100, 1) if total_tracked > 0 else 0,
        "no_change": no_change,
        "worsened": worsened,
        "date_range": {
            "from": date_from.isoformat(),
            "to": date_to.isoformat()
        }
    }


@router.get("/export/{report_type}")
async def export_report_csv(
    report_type: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Export report data as CSV
    """
    if report_type == "patients":
        # Export all patients
        result = await db.execute(
            select(Patient)
            .where(Patient.user_id == current_user.id)
            .order_by(Patient.created_at.desc())
        )
        patients = result.scalars().all()
        
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "ID", "External ID", "First Name", "Last Name", "ZIP Code",
            "Risk Level", "Risk Score", "Segment", "Created At"
        ])
        
        for p in patients:
            writer.writerow([
                p.id, p.external_id, p.first_name, p.last_name, p.zip_code,
                p.risk_level.value if p.risk_level else "",
                p.risk_score, p.adherence_segment,
                p.created_at.isoformat() if p.created_at else ""
            ])
        
        output.seek(0)
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode()),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=patients_export_{datetime.now().strftime('%Y%m%d')}.csv"}
        )
    
    elif report_type == "assessments":
        # Export all assessments
        result = await db.execute(
            select(AdherenceAssessment, Patient)
            .join(Patient)
            .where(Patient.user_id == current_user.id)
            .order_by(AdherenceAssessment.assessment_date.desc())
        )
        
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Assessment ID", "Patient ID", "Patient Name", "Assessment Date",
            "Risk Level", "Risk Score", "Care Gaps", "Segment"
        ])
        
        for assessment, patient in result.all():
            writer.writerow([
                assessment.id, patient.id,
                f"{patient.first_name} {patient.last_name}",
                assessment.assessment_date.isoformat(),
                assessment.overall_risk_level, assessment.risk_score,
                assessment.care_gap_count, assessment.insurance_segment
            ])
        
        output.seek(0)
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode()),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=assessments_export_{datetime.now().strftime('%Y%m%d')}.csv"}
        )
    
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown export type: {report_type}"
        )
