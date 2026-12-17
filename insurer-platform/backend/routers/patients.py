"""
ProGen Health Adherence Platform - Patients Router
Patient CRUD operations and enrichment endpoints
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
import httpx
import logging

from database import get_db
from models import User, Patient, AdherenceAssessment, RiskLevel

# Setup logging
logger = logging.getLogger(__name__)

from schemas import (
    PatientCreate, 
    PatientResponse, 
    PatientEnrichmentRequest,
    PatientEnrichmentResponse,
    AdherenceAssessmentResponse
)
from auth import get_current_active_user
from config import settings

router = APIRouter(prefix="/api/patients", tags=["Patients"])


async def call_enrichment_api(patient_data: dict) -> dict:
    """Call the enrichment API to get patient risk data"""
    # No timeout - Gemini web searches take variable time, response will come eventually
    async with httpx.AsyncClient(timeout=None) as client:
        try:
            # Use the comprehensive enrichment endpoint
            response = await client.post(
                f"{settings.enrichment_api_url}/api/v1/enrich-patient-comprehensive",
                json=patient_data
            )
            response.raise_for_status()
            
            # Transform the response to match our expected format
            raw_data = response.json()
            
            # Build the expected response structure
            census_data = raw_data.get("census_data", {})
            sdoh = raw_data.get("social_determinants", {})
            insurance_analytics = raw_data.get("insurance_analytics", {})
            live_intelligence = raw_data.get("live_intelligence", {})
            
            # Extract key metrics
            derived_metrics = census_data.get("derived_metrics", {})
            area_stats = census_data.get("area_statistics", {})
            zbp_data = census_data.get("zbp_data", {})
            
            # Calculate risk score from SDOH factors
            risk_factors = []
            risk_score = 0.3  # Lower base score - let factors determine risk
            
            poverty_rate = derived_metrics.get("poverty_rate_pct", 0) or derived_metrics.get("poverty_rate", 0) or 0
            if poverty_rate > 20:
                risk_score += 0.15
                risk_factors.append("High poverty area")
            elif poverty_rate > 10:
                risk_score += 0.08
                risk_factors.append("Moderate poverty area")
            
            uninsured_rate = area_stats.get("uninsured_rate", 0)
            if uninsured_rate > 15:
                risk_score += 0.12
                risk_factors.append("High uninsured rate")
            elif uninsured_rate > 8:
                risk_score += 0.06
                risk_factors.append("Moderate uninsured rate")
            
            median_income = derived_metrics.get("median_income", 50000) or 50000
            if median_income < 30000:
                risk_score += 0.1
                risk_factors.append("Low income area")
            elif median_income < 45000:
                risk_score += 0.05
                risk_factors.append("Below-average income area")
            
            # ========== HEALTHCARE ACCESS RISK FACTORS ==========
            # These are CRITICAL for medication adherence
            # Uses BOTH Census ZBP data AND Google Maps proximity data for accuracy
            
            # Check ZBP pharmacy access (Census establishment counts)
            zbp_access = zbp_data.get("access_levels", {})
            pharmacy_access = zbp_access.get("pharmacy_access", "unknown")
            healthcare_access = zbp_access.get("healthcare_facility_access", "unknown")
            
            # ZBP-based risk (establishment counts in ZIP)
            zbp_pharmacy_risk = 0
            zbp_healthcare_risk = 0
            
            if pharmacy_access in ["none", "limited"]:
                zbp_pharmacy_risk = 0.15
            elif pharmacy_access == "moderate":
                zbp_pharmacy_risk = 0.05
            
            if healthcare_access in ["none", "limited"]:
                zbp_healthcare_risk = 0.10
            
            # Google Maps proximity risk (if patient provides pharmacy_distance_miles)
            # This is MORE ACCURATE than ZBP because it measures actual travel distance
            google_pharmacy_risk = 0
            google_pharmacy_good = False  # Flag to indicate Google shows good access
            pharmacy_distance = patient_data.get("pharmacy_distance_miles")
            
            if pharmacy_distance is not None:
                if pharmacy_distance > 10:  # More than 10 miles
                    google_pharmacy_risk = 0.18  # Severe barrier
                    risk_factors.append(f"Nearest pharmacy is {pharmacy_distance:.1f} miles away - severe access barrier")
                elif pharmacy_distance > 5:  # More than 5 miles
                    google_pharmacy_risk = 0.12
                    risk_factors.append(f"Nearest pharmacy is {pharmacy_distance:.1f} miles away - significant barrier")
                elif pharmacy_distance > 3:  # More than 3 miles
                    google_pharmacy_risk = 0.06
                    risk_factors.append(f"Pharmacy distance ({pharmacy_distance:.1f} mi) may affect refill adherence")
                else:
                    # Google Maps shows GOOD access (< 3 miles) - this OVERRIDES Census "Limited"
                    google_pharmacy_good = True
            
            # Determine final pharmacy risk
            if google_pharmacy_good:
                # Google Maps confirms good access - ignore Census "Limited" (may be outdated)
                final_pharmacy_risk = 0
                # Note: We intentionally don't add a risk factor since access is good
            elif google_pharmacy_risk > 0:
                # Google Maps shows bad access - use maximum of both sources
                final_pharmacy_risk = max(zbp_pharmacy_risk, google_pharmacy_risk)
                if zbp_pharmacy_risk > 0 and zbp_pharmacy_risk != google_pharmacy_risk:
                    risk_factors.append(f"Census shows {pharmacy_access} pharmacy access in ZIP")
            else:
                # No Google Maps data - fall back to ZBP only
                final_pharmacy_risk = zbp_pharmacy_risk
                if final_pharmacy_risk > 0:
                    risk_factors.append(f"Limited pharmacy access in area (Census data)")
            
            risk_score += final_pharmacy_risk
            
            # Healthcare facility risk
            if zbp_healthcare_risk > 0:
                risk_score += zbp_healthcare_risk
                risk_factors.append("Limited healthcare facilities in area")
            
            # Check food access (affects overall health and chronic disease management)
            # Uses BOTH Census ZBP data AND Google Maps grocery proximity
            food_access = zbp_access.get("food_access", "unknown")
            zbp_food_risk = 0
            
            if food_access in ["food_desert", "none"]:
                zbp_food_risk = 0.10
            elif food_access == "limited":
                zbp_food_risk = 0.06
            
            # Google Maps food access (more accurate - based on actual proximity)
            google_food_risk = 0
            google_food_good = False  # Flag to indicate Google shows good food access
            grocery_distance = patient_data.get("grocery_distance_miles")
            grocery_count = patient_data.get("grocery_count_nearby")
            
            if grocery_count is not None and grocery_count == 0:
                # No grocery stores within search radius - definite food desert
                google_food_risk = 0.12
                risk_factors.append("FOOD DESERT: No grocery stores within 10-mile radius")
            elif grocery_distance is not None:
                if grocery_distance > 10:  # More than 10 miles to nearest grocery
                    google_food_risk = 0.12
                    risk_factors.append(f"Nearest grocery store is {grocery_distance:.1f} miles away - food desert")
                elif grocery_distance > 5:  # More than 5 miles
                    google_food_risk = 0.08
                    risk_factors.append(f"Nearest grocery store is {grocery_distance:.1f} miles away - limited food access")
                elif grocery_distance > 3:  # More than 3 miles
                    google_food_risk = 0.04
                    risk_factors.append(f"Grocery distance ({grocery_distance:.1f} mi) may affect healthy eating")
                else:
                    # Google Maps shows GOOD food access (< 3 miles) - overrides Census "food_desert"
                    google_food_good = True
            
            # Determine final food risk
            if google_food_good:
                # Google Maps confirms good food access - ignore Census food desert (may be outdated)
                final_food_risk = 0
            elif google_food_risk > 0:
                # Google Maps shows poor food access - use maximum of both sources
                final_food_risk = max(zbp_food_risk, google_food_risk)
                if zbp_food_risk > 0 and zbp_food_risk != google_food_risk:
                    risk_factors.append(f"Census also shows {food_access} food access in ZIP")
            else:
                # No Google Maps data - fall back to ZBP only
                final_food_risk = zbp_food_risk
                if final_food_risk > 0:
                    risk_factors.append(f"Food desert - limited healthy food access (Census data)")
            
            risk_score += final_food_risk
            
            # ========== LIVE INTELLIGENCE RISK MODIFIERS ==========
            # Apply real-time risk adjustments from Gemini Web Search
            
            risk_modifiers = live_intelligence.get("risk_modifiers", {})
            live_risk_adjustment = 0.0
            
            # Drug Supply Risk
            drug_risk = risk_modifiers.get("drug_supply_risk", 0)
            if drug_risk > 0:
                live_risk_adjustment += drug_risk
                risk_factors.append(f"Live Alert: Medication supply issues detected (+{int(drug_risk*100)}% risk)")
            
            # Disease Outbreak Risk
            outbreak_risk = risk_modifiers.get("outbreak_risk", 0)
            if outbreak_risk > 0:
                live_risk_adjustment += outbreak_risk
                risk_factors.append(f"Live Alert: Regional disease outbreak active (+{int(outbreak_risk*100)}% risk)")
            
            # Environmental Risk
            env_risk = risk_modifiers.get("environmental_risk", 0)
            if env_risk > 0:
                live_risk_adjustment += env_risk
                risk_factors.append(f"Live Alert: Environmental health hazard (+{int(env_risk*100)}% risk)")
            
            # Assistance Programs (Protective Factor)
            assistance_benefit = risk_modifiers.get("assistance_available", 0)
            if assistance_benefit < 0:
                live_risk_adjustment += assistance_benefit
                # Protective factors reduce risk
            
            # Apply total live adjustment
            risk_score += live_risk_adjustment
            
            # ========== TRANSFORM LIVE INTELLIGENCE FOR FRONTEND ==========
            # The frontend expects a different structure than what the enrichment API returns
            # API returns: drug_supply.alerts[], outbreaks.alerts[], etc.
            # Frontend expects: drug_alerts[], disease_outbreaks[], risk_modifiers.drug_supply_risk, etc.
            
            drug_supply = live_intelligence.get("drug_supply", {})
            outbreaks = live_intelligence.get("outbreaks", {})
            environmental = live_intelligence.get("environmental", {})
            assistance = live_intelligence.get("assistance_programs", {})
            
            # Transform drug alerts
            drug_alerts = []
            for alert in drug_supply.get("alerts", []):
                drug_alerts.append({
                    "medication": alert.get("drug", "Unknown"),
                    "alert_type": alert.get("type", "alert"),
                    "severity": alert.get("severity", "medium"),
                    "details": alert.get("type", "Drug supply issue detected"),
                    "source_url": ""
                })
            
            # Transform outbreak alerts
            disease_outbreaks = []
            for alert in outbreaks.get("alerts", []):
                disease_outbreaks.append({
                    "disease": alert.get("disease", "Unknown"),
                    "severity": alert.get("severity", "medium"),
                    "location": alert.get("region", "Your region"),
                    "details": f"{alert.get('disease', 'Disease')} outbreak detected in {alert.get('region', 'your area')}",
                    "source_url": ""
                })
            
            # Transform environmental data
            environmental_factors = []
            aqi = environmental.get("aqi", 0)
            aqi_category = environmental.get("aqi_category", "Unknown")
            if aqi > 0:
                environmental_factors.append({
                    "factor": "Air Quality Index (AQI)",
                    "current_status": f"AQI: {aqi} - {aqi_category}",
                    "health_impact": "Unhealthy air may affect respiratory conditions" if aqi > 100 else "Air quality is acceptable" if aqi > 50 else "Air quality is good",
                    "source_url": ""
                })
            
            # Transform assistance programs
            assistance_programs_list = []
            for prog in assistance.get("programs", []):
                assistance_programs_list.append({
                    "program_name": prog.get("name", "Unknown Program"),
                    "benefit": prog.get("benefit", "See program for details"),
                    "medication": "",  # Could be enhanced later
                    "eligibility": "",
                    "how_to_apply": "",
                    "source_url": prog.get("url", "")
                })
            
            # Build transformed live_intelligence for frontend
            transformed_live_intelligence = {
                "drug_alerts": drug_alerts,
                "disease_outbreaks": disease_outbreaks,
                "environmental_factors": environmental_factors,
                "assistance_programs": assistance_programs_list,
                "local_healthcare_news": [],
                "urgent_alerts": [],
                "risk_modifiers": {
                    "drug_supply_risk": drug_supply.get("risk_modifier", 0),
                    "outbreak_risk": outbreaks.get("risk_modifier", 0),
                    "environmental_risk": environmental.get("risk_modifier", 0),
                    "assistance_available": -0.05 if assistance_programs_list else 0  # Protective factor
                },
                "raw_analysis": {
                    "drug_supply": f"Found {len(drug_alerts)} drug supply alerts affecting medications in your area.",
                    "outbreak": f"Found {len(disease_outbreaks)} active disease outbreaks in your region.",
                    "environmental": f"Current AQI is {aqi} ({aqi_category})." if aqi > 0 else "Air quality data not available.",
                    "assistance": f"Found {len(assistance_programs_list)} patient assistance programs that may help with medication costs."
                },
                "sources_by_category": {
                    "drug_supply": drug_supply.get("sources", []),
                    "outbreak": outbreaks.get("sources", []),
                    "environmental": environmental.get("sources", []),
                    "assistance": assistance.get("sources", [])
                },
                "summary": live_intelligence.get("summary", "Live intelligence data retrieved."),
                "timestamp": live_intelligence.get("timestamp", ""),
                "all_sources": live_intelligence.get("all_sources", [])
            }
            
            # Check area risk score from enrichment API
            area_risk_score = area_stats.get("adherence_risk_score", 0)
            area_risk_level = area_stats.get("adherence_risk_level", "unknown")
            
            if area_risk_level == "critical":
                risk_score += 0.15
                risk_factors.append("Critical area-level adherence risk")
            elif area_risk_level == "high":
                risk_score += 0.10
                risk_factors.append("High area-level adherence risk")
            elif area_risk_level == "elevated":
                risk_score += 0.05
                risk_factors.append("Elevated area-level adherence risk")
            
            # Check SDOH healthcare access directly
            sdoh_healthcare = sdoh.get("healthcare_access", "unknown")
            if sdoh_healthcare in ["none", "limited", "very_limited"]:
                risk_score += 0.12
                risk_factors.append("SDOH indicates limited healthcare access")
            
            # Add patient-specific risk factors
            conditions = patient_data.get("chronic_conditions", [])
            if conditions:
                risk_score += min(len(conditions) * 0.05, 0.15)
                risk_factors.append(f"{len(conditions)} chronic conditions")
            
            medications = patient_data.get("current_medications", [])
            if len(medications) > 5:
                risk_score += 0.08
                risk_factors.append("Polypharmacy risk")
            
            # Cap risk score
            risk_score = min(risk_score, 1.0)
            
            # Determine risk level with adjusted thresholds
            if risk_score >= 0.70:
                overall_risk = "critical"
            elif risk_score >= 0.50:
                overall_risk = "high"
            elif risk_score >= 0.30:
                overall_risk = "medium"
            else:
                overall_risk = "low"
            
            # Predict medication adherence (inversely related to risk)
            # Higher risk = lower predicted adherence
            adherence_score = max(0.2, 1.0 - risk_score * 0.8)
            
            # Generate recommendations based on identified risk factors
            recommendations = []
            
            # Pharmacy access recommendations (CRITICAL for adherence)
            if any("pharmacy access" in f.lower() for f in risk_factors):
                recommendations.append({
                    "recommendation": "Enroll in mail-order pharmacy program for 90-day supplies",
                    "priority": "high"
                })
                recommendations.append({
                    "recommendation": "Consider pharmacy delivery services",
                    "priority": "high"
                })
            
            # Healthcare access recommendations
            if any("healthcare" in f.lower() and ("limited" in f.lower() or "access" in f.lower()) for f in risk_factors):
                recommendations.append({
                    "recommendation": "Connect with telehealth services for remote care",
                    "priority": "high"
                })
                recommendations.append({
                    "recommendation": "Assign dedicated care coordinator",
                    "priority": "high"
                })
            
            # Food desert recommendations
            if any("food desert" in f.lower() for f in risk_factors):
                recommendations.append({
                    "recommendation": "Connect with community food assistance programs",
                    "priority": "medium"
                })
            
            if "High poverty area" in risk_factors:
                recommendations.append({
                    "recommendation": "Consider financial assistance programs and copay assistance",
                    "priority": "high"
                })
            if "High uninsured rate" in risk_factors:
                recommendations.append({
                    "recommendation": "Evaluate insurance options and enrollment assistance",
                    "priority": "high"
                })
            if "Polypharmacy risk" in risk_factors:
                recommendations.append({
                    "recommendation": "Medication therapy management review",
                    "priority": "medium"
                })
            if conditions:
                recommendations.append({
                    "recommendation": "Disease management program enrollment",
                    "priority": "high" if len(conditions) > 2 else "medium"
                })
            
            # Map population_segmentation to adherence_segment for frontend compatibility
            population_seg = insurance_analytics.get("population_segmentation", {})
            adherence_segment = {
                "segment": population_seg.get("segment", "unknown"),
                "description": f"Management strategy: {population_seg.get('management_strategy', 'standard')}. " + 
                              ", ".join(population_seg.get("characteristics", [])) if population_seg.get("characteristics") else "",
                "characteristics": population_seg.get("characteristics", []),
                "management_strategy": population_seg.get("management_strategy", "standard")
            }
            
            return {
                "risk_assessment": {
                    "overall_risk": overall_risk,
                    "risk_score": round(risk_score, 3),
                    "risk_factors": risk_factors
                },
                "medication_adherence": {
                    "predicted_adherence_score": round(adherence_score, 3),
                    "adherence_risk": "high" if adherence_score < 0.5 else "medium" if adherence_score < 0.7 else "low"
                },
                "sdoh_factors": {
                    "risk_factors": risk_factors,
                    "poverty_rate": poverty_rate,
                    "uninsured_rate": uninsured_rate,
                    "median_income": median_income,
                    # Include the direct SDOH fields that frontend expects
                    "income_level": sdoh.get("income_level", "unknown"),
                    "education_level": sdoh.get("education_level", "unknown"),
                    "healthcare_access": sdoh.get("healthcare_access", "unknown"),
                    "employment_stability": sdoh.get("employment_stability", "unknown"),
                    "raw_sdoh": sdoh
                },
                "care_gaps": {
                    "identified_gaps": [],
                    "gap_count": 0
                },
                "recommendations": {
                    "interventions": recommendations
                },
                "insurance_analytics": {
                    **insurance_analytics,
                    "adherence_segment": adherence_segment
                },
                "live_intelligence": transformed_live_intelligence,
                "raw_enrichment_data": raw_data
            }
            
        except httpx.HTTPError as e:
            logger.error(f"Enrichment API call failed: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Enrichment API unavailable: {str(e)}"
            )


def map_risk_level(risk_string: str) -> RiskLevel:
    """Map risk level string to enum"""
    mapping = {
        "critical": RiskLevel.CRITICAL,
        "high": RiskLevel.HIGH,
        "medium": RiskLevel.MEDIUM,
        "moderate": RiskLevel.MEDIUM,
        "low": RiskLevel.LOW
    }
    return mapping.get(risk_string.lower(), RiskLevel.MEDIUM)


@router.post("/", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    patient_data: PatientCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Create a new patient record
    """
    new_patient = Patient(
        user_id=current_user.id,
        external_id=patient_data.external_id,
        first_name=patient_data.first_name,
        last_name=patient_data.last_name,
        date_of_birth=patient_data.date_of_birth,
        zip_code=patient_data.zip_code,
        gender=patient_data.gender,
        chronic_conditions=patient_data.chronic_conditions,
        current_medications=patient_data.current_medications,
        insurance_type=patient_data.insurance_type
    )
    
    db.add(new_patient)
    await db.commit()
    await db.refresh(new_patient)
    
    return new_patient


@router.get("/", response_model=List[PatientResponse])
async def list_patients(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    risk_level: Optional[str] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    List all patients for the current user with optional filters
    """
    query = select(Patient).where(Patient.user_id == current_user.id)
    
    if risk_level:
        query = query.where(Patient.risk_level == map_risk_level(risk_level))
    
    if search:
        search_term = f"%{search}%"
        query = query.where(
            (Patient.first_name.ilike(search_term)) |
            (Patient.last_name.ilike(search_term)) |
            (Patient.external_id.ilike(search_term)) |
            (Patient.zip_code.ilike(search_term))
        )
    
    query = query.offset(skip).limit(limit).order_by(Patient.created_at.desc())
    
    result = await db.execute(query)
    patients = result.scalars().all()
    
    return patients


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get a specific patient by ID
    """
    result = await db.execute(
        select(Patient).where(
            and_(Patient.id == patient_id, Patient.user_id == current_user.id)
        )
    )
    patient = result.scalar_one_or_none()
    
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )
    
    return patient


@router.put("/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: int,
    patient_data: PatientCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Update a patient record
    """
    result = await db.execute(
        select(Patient).where(
            and_(Patient.id == patient_id, Patient.user_id == current_user.id)
        )
    )
    patient = result.scalar_one_or_none()
    
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )
    
    # Update fields
    for field, value in patient_data.model_dump(exclude_unset=True).items():
        setattr(patient, field, value)
    
    await db.commit()
    await db.refresh(patient)
    
    return patient


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_patient(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Delete a patient record
    """
    result = await db.execute(
        select(Patient).where(
            and_(Patient.id == patient_id, Patient.user_id == current_user.id)
        )
    )
    patient = result.scalar_one_or_none()
    
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )
    
    await db.delete(patient)
    await db.commit()


@router.post("/{patient_id}/enrich", response_model=PatientEnrichmentResponse)
async def enrich_patient(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Enrich an existing patient with risk assessment data
    """
    result = await db.execute(
        select(Patient).where(
            and_(Patient.id == patient_id, Patient.user_id == current_user.id)
        )
    )
    patient = result.scalar_one_or_none()
    
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )
    
    # Calculate age from DOB if available
    age = None
    if patient.date_of_birth:
        from datetime import date
        today = date.today()
        age = today.year - patient.date_of_birth.year - (
            (today.month, today.day) < (patient.date_of_birth.month, patient.date_of_birth.day)
        )
    
    # Prepare enrichment request
    enrichment_request = {
        "zip_code": patient.zip_code,
        "age": age,
        "gender": patient.gender,
        "chronic_conditions": patient.chronic_conditions or [],
        "current_medications": patient.current_medications or [],
        "insurance_type": patient.insurance_type
    }
    
    # Call enrichment API
    enrichment_data = await call_enrichment_api(enrichment_request)
    
    # Update patient with enrichment results
    risk_assessment = enrichment_data.get("risk_assessment", {})
    patient.risk_level = map_risk_level(risk_assessment.get("overall_risk", "medium"))
    patient.risk_score = risk_assessment.get("risk_score", 0.5)
    patient.adherence_segment = enrichment_data.get("insurance_analytics", {}).get("adherence_segment", {}).get("segment")
    patient.enrichment_data = enrichment_data
    
    # Create assessment record
    assessment = AdherenceAssessment(
        patient_id=patient.id,
        overall_risk_level=risk_assessment.get("overall_risk", "medium"),
        risk_score=risk_assessment.get("risk_score", 0.5),
        medication_adherence_score=enrichment_data.get("medication_adherence", {}).get("predicted_adherence_score"),
        care_gap_count=len(enrichment_data.get("care_gaps", {}).get("identified_gaps", [])),
        sdoh_risk_factors=enrichment_data.get("sdoh_factors", {}).get("risk_factors", []),
        recommendations=[
            rec.get("recommendation", "") 
            for rec in enrichment_data.get("recommendations", {}).get("interventions", [])
        ],
        insurance_segment=patient.adherence_segment,
        assessment_data=enrichment_data
    )
    
    db.add(assessment)
    await db.commit()
    await db.refresh(patient)
    
    return PatientEnrichmentResponse(
        patient_id=patient.id,
        risk_assessment=enrichment_data.get("risk_assessment", {}),
        medication_adherence=enrichment_data.get("medication_adherence", {}),
        sdoh_factors=enrichment_data.get("sdoh_factors", {}),
        care_gaps=enrichment_data.get("care_gaps", {}),
        recommendations=enrichment_data.get("recommendations", {}),
        insurance_analytics=enrichment_data.get("insurance_analytics", {}),
        raw_enrichment_data=enrichment_data.get("raw_enrichment_data", {}),
        live_intelligence=enrichment_data.get("live_intelligence", {})
    )


@router.post("/enrich-direct", response_model=PatientEnrichmentResponse)
async def enrich_patient_direct(
    request: PatientEnrichmentRequest,
    current_user: User = Depends(get_current_active_user)
):
    """
    Direct enrichment without creating a patient record
    Useful for quick lookups and testing
    """
    # Prepare enrichment request
    enrichment_request = {
        "zip_code": request.zip_code,
        "age": request.age,
        "gender": request.gender,
        "chronic_conditions": request.chronic_conditions or [],
        "current_medications": request.current_medications or [],
        "insurance_type": request.insurance_type,
        "recent_hospitalizations": request.recent_hospitalizations,
        "missed_appointments_last_year": request.missed_appointments_last_year,
        "pharmacy_distance_miles": request.pharmacy_distance_miles,
        "grocery_distance_miles": request.grocery_distance_miles,
        "grocery_count_nearby": request.grocery_count_nearby
    }
    
    # Call enrichment API
    enrichment_data = await call_enrichment_api(enrichment_request)
    
    return PatientEnrichmentResponse(
        patient_id=None,
        risk_assessment=enrichment_data.get("risk_assessment", {}),
        medication_adherence=enrichment_data.get("medication_adherence", {}),
        sdoh_factors=enrichment_data.get("sdoh_factors", {}),
        care_gaps=enrichment_data.get("care_gaps", {}),
        recommendations=enrichment_data.get("recommendations", {}),
        insurance_analytics=enrichment_data.get("insurance_analytics", {}),
        raw_enrichment_data=enrichment_data.get("raw_enrichment_data", {}),
        live_intelligence=enrichment_data.get("live_intelligence", {})
    )


@router.get("/{patient_id}/assessments", response_model=List[AdherenceAssessmentResponse])
async def get_patient_assessments(
    patient_id: int,
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get assessment history for a patient
    """
    # Verify patient belongs to user
    result = await db.execute(
        select(Patient).where(
            and_(Patient.id == patient_id, Patient.user_id == current_user.id)
        )
    )
    patient = result.scalar_one_or_none()
    
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )
    
    # Get assessments
    result = await db.execute(
        select(AdherenceAssessment)
        .where(AdherenceAssessment.patient_id == patient_id)
        .order_by(AdherenceAssessment.assessment_date.desc())
        .limit(limit)
    )
    assessments = result.scalars().all()
    
    return assessments
