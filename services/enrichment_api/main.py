"""
ProGen Healthcare AI - Patient Data Enrichment API
API that takes a ZIP code and derives comprehensive patient data using Census and other public APIs
"""

from fastapi import FastAPI, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import datetime
import yaml
import logging
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Import enrichment service
from services.data_enrichment import DataEnrichmentService

# Load configuration
with open("config.yaml", "r") as f:
    config = yaml.safe_load(f)

# Setup logging
log_file = config["logging"].get("file", "logs/enrichment_api.log")
os.makedirs(os.path.dirname(log_file), exist_ok=True)

logging.basicConfig(
    level=getattr(logging, config["logging"]["level"]),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="ProGen Healthcare AI - Patient Data Enrichment API",
    description="Derive comprehensive patient data from ZIP code using Census and public APIs",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=config["api"]["cors_origins"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize enrichment service
enrichment_service = DataEnrichmentService(config)


# Request/Response Models
class PatientDataInput(BaseModel):
    """Patient data input for enrichment - provide actual patient data, Census will fill SDOH"""
    patient_id: Optional[str] = Field(None, description="Patient ID (auto-generated if not provided)")
    demographics: Dict[str, Any] = Field(..., description="Patient demographics including zip_code")
    current_medications: List[Dict[str, Any]] = Field(..., description="Current medications list")
    adherence_history: Optional[List[Dict[str, Any]]] = Field(default=[], description="Medication adherence history")
    clinical_data: Dict[str, Any] = Field(..., description="Clinical data (diagnoses, vitals, lab results)")
    insurance: Dict[str, Any] = Field(..., description="Insurance information")
    behavioral_data: Optional[Dict[str, Any]] = Field(default={}, description="Behavioral data (optional)")
    additional_notes: Optional[str] = Field(None, description="Additional clinical notes")

class EnrichedPatientData(BaseModel):
    """Enriched patient data with Census-derived SDOH"""
    patient_id: str
    demographics: Dict[str, Any]
    current_medications: List[Dict[str, Any]]
    adherence_history: List[Dict[str, Any]]
    clinical_data: Dict[str, Any]
    social_determinants: Dict[str, Any]
    insurance: Dict[str, Any]
    behavioral_data: Dict[str, Any]
    census_data: Dict[str, Any]
    additional_notes: Optional[str]
    generated_at: str
    data_sources: List[str]


class ZipCodeDataResponse(BaseModel):
    """Raw ZIP code data"""
    zip_code: str
    census_data: Dict[str, Any]
    derived_metrics: Dict[str, Any]
    timestamp: str

class PatientEnrichmentRequest(BaseModel):
    """Request model for comprehensive patient enrichment"""
    zip_code: str
    age: Optional[int] = None
    gender: Optional[str] = None
    chronic_conditions: List[str] = []
    current_medications: List[str] = []
    insurance_type: Optional[str] = None
    recent_hospitalizations: Optional[int] = 0
    missed_appointments_last_year: Optional[int] = 0
    pharmacy_distance_miles: Optional[float] = None
    grocery_distance_miles: Optional[float] = None
    grocery_count_nearby: Optional[int] = None


# API Endpoints

@app.get("/", response_model=Dict[str, str])
async def root():
    """Root endpoint"""
    return {
        "message": "ProGen Healthcare AI - Patient Data Enrichment API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health", response_model=Dict[str, str])
async def health_check():
    """Health check endpoint"""
    census_key = os.getenv("CENSUS_API_KEY")
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "census_api_configured": "yes" if census_key else "no"
    }


@app.get(
    "/api/v1/zip-code-data",
    response_model=ZipCodeDataResponse,
    summary="Get raw Census data for ZIP code",
    description="Retrieve demographic, economic, and social data from Census API for a ZIP code"
)
async def get_zip_code_data(
    zip_code: str = Query(
        ...,
        description="5-digit ZIP code",
        pattern=r"^\d{5}$"
    )
):
    """
    Get comprehensive Census data for a ZIP code.
    
    Returns:
    - Population demographics
    - Income and poverty statistics
    - Education levels
    - Housing characteristics
    - Transportation access
    - Race/ethnicity distribution
    - Derived metrics (poverty rate, rent burden, etc.)
    """
    try:
        logger.info(f"Fetching ZIP code data for: {zip_code}")
        
        census_data = await enrichment_service.get_census_data(zip_code)
        derived_metrics = enrichment_service.calculate_derived_metrics(census_data)
        
        return ZipCodeDataResponse(
            zip_code=zip_code,
            census_data=census_data,
            derived_metrics=derived_metrics,
            timestamp=datetime.utcnow().isoformat()
        )
        
    except Exception as e:
        logger.error(f"Error fetching ZIP code data: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching ZIP code data: {str(e)}"
        )


@app.get(
    "/api/v1/enrich-patient-simple",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Enrich patient with Census SDOH (query params)",
    description="Simple endpoint - just provide ZIP code and get back Census-enriched SDOH data"
)
async def enrich_patient_simple(
    zip_code: str = Query(
        ...,
        description="5-digit ZIP code",
        pattern=r"^\d{5}$"
    ),
    patient_id: Optional[str] = Query(
        None,
        description="Patient ID (optional, auto-generated if not provided)"
    )
):
    """
    Simple enrichment endpoint using query parameters.
    
    Just provide ZIP code, get back comprehensive Census-based SDOH.
    This returns only the social determinants and Census data.
    """
    try:
        logger.info(f"Simple enrichment for ZIP: {zip_code}")
        
        # Get Census data
        census_data = await enrichment_service.get_census_data(zip_code)
        derived_metrics = enrichment_service.calculate_derived_metrics(census_data)
        
        # Get enhanced census data (SAHIE, SAIPE, CRE)
        sahie_data = None
        saipe_data = None
        cre_data = None
        try:
            county_info = await enrichment_service.get_county_from_zip(zip_code)
            if county_info and county_info.get("state_fips") and county_info.get("county_fips"):
                sahie_data = await enrichment_service.get_sahie_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                saipe_data = await enrichment_service.get_saipe_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                cre_data = await enrichment_service.get_cre_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
        except Exception as e:
            logger.warning(f"Could not fetch county-level census data: {str(e)}")
        
        # Get ZBP data (ZIP code level)
        zbp_data = None
        try:
            zbp_data = await enrichment_service.get_zbp_data(zip_code)
        except Exception as e:
            logger.warning(f"Could not fetch ZBP data: {str(e)}")
        
        # Get geographic data for rural isolation scoring (NEW)
        geo_data = None
        try:
            geo_data = await enrichment_service.census_db.get_geographic_data(zip_code)
        except Exception as e:
            logger.warning(f"Could not fetch geographic data: {str(e)}")
        
        # Generate SDOH with all census data sources
        sdoh = enrichment_service._generate_sdoh_from_census(census_data, derived_metrics, sahie_data, saipe_data, cre_data, zbp_data)
        
        # Build data sources list
        data_sources = ["US Census Bureau ACS"]
        if sahie_data:
            data_sources.append("SAHIE")
        if saipe_data:
            data_sources.append("SAIPE")
        if cre_data:
            data_sources.append("CRE")
        if zbp_data:
            data_sources.append("ZBP")
        if geo_data:
            data_sources.append("Geographic")
        
        # Calculate area statistics (now includes rural isolation score)
        area_stats = enrichment_service.get_area_health_statistics(census_data, zbp_data, sahie_data, saipe_data, cre_data, geo_data)
        
        # Calculate insurance analytics
        insurance_analytics = enrichment_service.calculate_insurance_analytics(
            census_data, sahie_data, saipe_data, cre_data, zbp_data, area_stats
        )
        
        return {
            "patient_id": patient_id or f"PT-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "zip_code": zip_code,
            "social_determinants": sdoh,
            "census_data": {
                "raw_census_data": census_data,
                "derived_metrics": derived_metrics,
                "area_statistics": area_stats,
                "sahie_data": sahie_data,
                "saipe_data": saipe_data,
                "cre_data": cre_data,
                "zbp_data": zbp_data,
                "geographic_data": geo_data
            },
            "insurance_analytics": insurance_analytics,
            "data_sources": data_sources,
            "enriched_at": datetime.now().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        if "not found" in error_msg.lower():
            status_code = status.HTTP_404_NOT_FOUND
        else:
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            logger.error(f"Error: {error_msg}", exc_info=True)
        raise HTTPException(status_code=status_code, detail=error_msg)


@app.post(
    "/api/v1/enrich-patient",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Enrich patient data with Census-based SDOH (JSON body)",
    description="Takes real patient data (JSON) and enriches social determinants from Census data"
)
async def enrich_patient_data(patient_input: PatientDataInput):
    """
    Enrich actual patient data with Census-derived SDOH.
    
    Provide real patient data, API adds social determinants from Census.
    """
    try:
        zip_code = patient_input.demographics.get("zip_code")
        if not zip_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="demographics.zip_code is required"
            )
        
        logger.info(f"Enriching patient with Census SDOH for ZIP: {zip_code}")
        
        # Get Census data
        census_data = await enrichment_service.get_census_data(zip_code)
        derived_metrics = enrichment_service.calculate_derived_metrics(census_data)
        
        # Get enhanced census data (SAHIE, SAIPE, CRE)
        sahie_data = None
        saipe_data = None
        cre_data = None
        try:
            county_info = await enrichment_service.get_county_from_zip(zip_code)
            if county_info and county_info.get("state_fips") and county_info.get("county_fips"):
                sahie_data = await enrichment_service.get_sahie_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                saipe_data = await enrichment_service.get_saipe_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                cre_data = await enrichment_service.get_cre_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                if sahie_data:
                    logger.info(f"Retrieved SAHIE data for county: {county_info.get('county_name')}")
                if saipe_data:
                    logger.info(f"Retrieved SAIPE data for county: {county_info.get('county_name')}")
                if cre_data:
                    logger.info(f"Retrieved CRE data for county: {county_info.get('county_name')}")
        except Exception as e:
            logger.warning(f"Could not fetch county-level census data: {str(e)}")
        
        # Get ZBP data (ZIP code level)
        zbp_data = None
        try:
            zbp_data = await enrichment_service.get_zbp_data(zip_code)
            if zbp_data:
                logger.info(f"Retrieved ZBP data for ZIP: {zip_code}")
        except Exception as e:
            logger.warning(f"Could not fetch ZBP data: {str(e)}")
        
        # Get geographic data for rural isolation scoring (NEW)
        geo_data = None
        try:
            geo_data = await enrichment_service.census_db.get_geographic_data(zip_code)
            if geo_data:
                logger.info(f"Retrieved geographic data for ZIP: {zip_code}")
        except Exception as e:
            logger.warning(f"Could not fetch geographic data: {str(e)}")
        
        # Generate SDOH with all census data sources
        sdoh = enrichment_service._generate_sdoh_from_census(census_data, derived_metrics, sahie_data, saipe_data, cre_data, zbp_data)
        
        # Build data sources list
        data_sources = ["User provided data", "US Census Bureau ACS"]
        if sahie_data:
            data_sources.append("SAHIE (Small Area Health Insurance Estimates)")
        if saipe_data:
            data_sources.append("SAIPE (Small Area Income and Poverty Estimates)")
        if cre_data:
            data_sources.append("CRE (Community Resilience Estimates)")
        if zbp_data:
            data_sources.append("ZBP (ZIP Code Business Patterns)")
        if geo_data:
            data_sources.append("Geographic (ZIP Boundary & Isolation)")
        
        # Calculate area statistics (now includes rural isolation score)
        area_stats = enrichment_service.get_area_health_statistics(census_data, zbp_data, sahie_data, saipe_data, cre_data, geo_data)
        
        # Calculate insurance analytics
        insurance_analytics = enrichment_service.calculate_insurance_analytics(
            census_data, sahie_data, saipe_data, cre_data, zbp_data, area_stats
        )
        
        enriched_data = {
            "patient_id": patient_input.patient_id or f"PT-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "demographics": patient_input.demographics,
            "current_medications": patient_input.current_medications,
            "adherence_history": patient_input.adherence_history or [],
            "clinical_data": patient_input.clinical_data,
            "social_determinants": sdoh,
            "insurance": patient_input.insurance,
            "behavioral_data": patient_input.behavioral_data or {},
            "census_data": {
                "zip_code": zip_code,
                "raw_census_data": census_data,
                "derived_metrics": derived_metrics,
                "area_statistics": area_stats,
                "sahie_data": sahie_data,
                "saipe_data": saipe_data,
                "cre_data": cre_data,
                "zbp_data": zbp_data
            },
            "insurance_analytics": insurance_analytics,
            "additional_notes": patient_input.additional_notes,
            "enriched_at": datetime.now().isoformat(),
            "data_sources": data_sources
        }
        
        return enriched_data
        
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        if "not found" in error_msg.lower():
            status_code = status.HTTP_404_NOT_FOUND
        else:
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            logger.error(f"Error: {error_msg}", exc_info=True)
        raise HTTPException(status_code=status_code, detail=error_msg)


@app.post(
    "/api/v1/generate-patient",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="[DEMO] Generate mock patient from ZIP",
    description="Generate complete mock patient for testing - use /enrich-patient for real data"
)
async def enrich_patient_from_zip(
    zip_code: str = Query(
        ...,
        description="5-digit ZIP code",
        pattern=r"^\d{5}$"
    ),
    age: Optional[int] = Query(
        None,
        ge=18,
        le=120,
        description="Patient age (optional, will be derived from area demographics if not provided)"
    ),
    gender: Optional[str] = Query(
        None,
        description="Patient gender (optional)",
        pattern="^(male|female|other)$"
    ),
    include_notes: bool = Query(
        True,
        description="Include additional clinical notes"
    )
):
    """
    **[DEMO/TESTING ONLY]** Generate mock patient data from ZIP code.
    
    ⚠️ This generates MOCK clinical data, medications, and adherence history.
    
    **For real patient data, use POST /api/v1/enrich-patient instead.**
    
    This endpoint:
    1. Fetches real Census data for the ZIP code
    2. Generates mock clinical data based on area demographics
    3. Generates mock medications and adherence patterns
    
    Data Sources:
    - US Census Bureau (ACS 5-Year Estimates) - REAL
    - Clinical data, medications - MOCK/GENERATED
    """
    try:
        logger.info(f"Generating mock patient for ZIP: {zip_code}")
        
        patient_data = await enrichment_service.enrich_patient_from_zip(
            zip_code=zip_code,
            age=age,
            gender=gender,
            include_notes=include_notes
        )
        
        logger.info(f"Successfully generated mock patient: {patient_data['patient_id']}")
        return patient_data
        
    except Exception as e:
        error_msg = str(e)
        
        if "not found" in error_msg.lower() or "no data found" in error_msg.lower():
            status_code = status.HTTP_404_NOT_FOUND
            logger.warning(f"ZIP code data not found: {zip_code}")
        else:
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            logger.error(f"Error generating patient: {error_msg}", exc_info=True)
        
        raise HTTPException(
            status_code=status_code,
            detail=error_msg
        )


@app.get(
    "/api/v1/area-statistics",
    response_model=Dict[str, Any],
    summary="Get area statistics summary",
    description="Get summary statistics for an area to understand health risk factors"
)
async def get_area_statistics(
    zip_code: str = Query(
        ...,
        description="5-digit ZIP code",
        pattern=r"^\d{5}$"
    )
):
    """
    Get area-level statistics that inform health risk.
    
    Returns:
    - Economic indicators (poverty rate, median income)
    - Education levels
    - Housing stability
    - Transportation access
    - Healthcare access proxies
    - Population health risk factors
    """
    try:
        logger.info(f"Fetching area statistics for: {zip_code}")
        
        census_data = await enrichment_service.get_census_data(zip_code)
        
        # Try to get ZBP data for comprehensive adherence risk
        # Get county-level data (SAHIE, SAIPE, CRE)
        sahie_data = None
        saipe_data = None
        cre_data = None
        try:
            county_info = await enrichment_service.get_county_from_zip(zip_code)
            if county_info and county_info.get("state_fips") and county_info.get("county_fips"):
                sahie_data = await enrichment_service.get_sahie_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                saipe_data = await enrichment_service.get_saipe_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                cre_data = await enrichment_service.get_cre_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
        except Exception:
            pass
        
        # Get ZIP-level facility data
        zbp_data = None
        try:
            zbp_data = await enrichment_service.get_zbp_data(zip_code)
        except Exception:
            pass
        
        # Get geographic data for rural isolation scoring (NEW)
        geo_data = None
        try:
            geo_data = await enrichment_service.census_db.get_geographic_data(zip_code)
        except Exception:
            pass
        
        # Calculate statistics with all available data sources (now includes rural isolation score)
        statistics = enrichment_service.get_area_health_statistics(census_data, zbp_data, sahie_data, saipe_data, cre_data, geo_data)
        
        return {
            "zip_code": zip_code,
            "statistics": statistics,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error fetching area statistics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@app.post(
    "/api/v1/enrich-patient-comprehensive",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Comprehensive patient enrichment with Live Intelligence",
    description="Enrich patient data with Census SDOH and Gemini Live Intelligence"
)
async def enrich_patient_comprehensive(request: PatientEnrichmentRequest):
    """
    Comprehensive enrichment endpoint.
    
    Takes full patient context and returns:
    1. Census-based SDOH data
    2. Live Intelligence from Gemini (Web Search)
    3. Combined risk factors
    """
    try:
        logger.info(f"Comprehensive enrichment for ZIP: {request.zip_code}")
        
        # 1. Get Census Data (same as simple)
        census_data = await enrichment_service.get_census_data(request.zip_code)
        derived_metrics = enrichment_service.calculate_derived_metrics(census_data)
        
        # Get enhanced census data
        sahie_data = None
        saipe_data = None
        cre_data = None
        try:
            county_info = await enrichment_service.get_county_from_zip(request.zip_code)
            if county_info and county_info.get("state_fips") and county_info.get("county_fips"):
                sahie_data = await enrichment_service.get_sahie_data(
                    county_info["state_fips"], county_info["county_fips"]
                )
                saipe_data = await enrichment_service.get_saipe_data(
                    county_info["state_fips"], county_info["county_fips"]
                )
                cre_data = await enrichment_service.get_cre_data(
                    county_info["state_fips"], county_info["county_fips"]
                )
        except Exception:
            pass
            
        # Get ZBP data
        zbp_data = None
        try:
            zbp_data = await enrichment_service.get_zbp_data(request.zip_code)
        except Exception:
            pass
        
        # Get geographic data for rural isolation scoring (NEW)
        geo_data = None
        try:
            geo_data = await enrichment_service.census_db.get_geographic_data(request.zip_code)
        except Exception:
            pass
            
        # 2. Get Live Intelligence from Gemini
        live_intelligence = await enrichment_service.get_live_intelligence(request.dict())
        
        # 3. Construct Response (now includes rural isolation score)
        area_stats = enrichment_service.get_area_health_statistics(
            census_data, zbp_data, sahie_data, saipe_data, cre_data, geo_data
        )
        
        # Generate SDOH from census data
        sdoh = enrichment_service._generate_sdoh_from_census(
            census_data, area_stats, sahie_data, saipe_data, cre_data, zbp_data
        )
        
        # Calculate insurance analytics
        insurance_analytics = enrichment_service.calculate_insurance_analytics(
            census_data, sahie_data, saipe_data, cre_data, zbp_data, area_stats
        )
        
        return {
            "census_data": {
                "demographics": census_data,
                "derived_metrics": derived_metrics,
                "area_statistics": area_stats,
                "zbp_data": zbp_data,
                "sahie_data": sahie_data,
                "saipe_data": saipe_data,
                "cre_data": cre_data
            },
            "social_determinants": sdoh,
            "insurance_analytics": insurance_analytics,
            "live_intelligence": live_intelligence
        }
        
    except Exception as e:
        logger.error(f"Error in comprehensive enrichment: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in comprehensive enrichment: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=config["api"]["host"],
        port=config["api"]["port"],
        reload=False  # Disabled for stability
    )
