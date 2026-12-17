"""
Data Enrichment Service
Uses Census API and other public data sources to enrich patient data from ZIP code
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import random
import uuid
import httpx
import os

# Use fast single-call service instead of slow multi-call service
from .gemini_web_search_fast import GeminiWebSearchServiceFast

# Use database client for cached Census data
from .census_db_client import CensusDBClient

import logging

# Setup logging
logger = logging.getLogger(__name__)

class DataEnrichmentService:
    """Service for enriching patient data from ZIP code using cached database + live intelligence"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        
        # Initialize database client for Census data (replaces API calls)
        self.census_db = CensusDBClient()
        logger.info("Using cached Census data from database instead of API calls")
            
        # Initialize Gemini Service (using fast version - 1 call instead of 8)
        self.gemini_service = GeminiWebSearchServiceFast(
            api_key=os.getenv("GEMINI_API_KEY")
        )
        
        # Census API settings
        self.acs_year = config["census"]["acs_year"]
        self.acs_year_1year = config["census"].get("acs_year_1year", "2023")  # 1-Year data (more recent)
        self.acs_survey = config["census"]["acs_survey"]  # Default survey (acs5)
        self.try_acs_1year = config["census"].get("try_acs_1year_first", True)  # Try 1-Year first
        
        # Initialize data templates
        self._initialize_data_templates()
    
    async def get_live_intelligence(self, patient_data: Dict[str, Any]) -> Dict[str, Any]:
        """Get real-time intelligence from Gemini web search"""
        logger.info(f"[LiveIntel] get_live_intelligence called with patient_data keys: {patient_data.keys()}")
        
        # Get Gemini intelligence (drug alerts, outbreaks, air quality, assistance programs)
        gemini_intel = await self.gemini_service.get_live_intelligence(patient_data)
        logger.info(f"[LiveIntel] Gemini intel keys: {gemini_intel.keys() if gemini_intel else 'None'}")
        
        return gemini_intel
    
    def _initialize_data_templates(self):
        """Initialize medical data templates"""
        
        # Common medications by condition
        self.medications_by_condition = {
            "diabetes": [
                {"name": "Metformin", "dosage": "500mg", "frequency": "twice daily"},
                {"name": "Metformin", "dosage": "1000mg", "frequency": "twice daily"},
                {"name": "Glipizide", "dosage": "5mg", "frequency": "once daily"},
            ],
            "hypertension": [
                {"name": "Lisinopril", "dosage": "10mg", "frequency": "once daily"},
                {"name": "Amlodipine", "dosage": "5mg", "frequency": "once daily"},
                {"name": "Losartan", "dosage": "50mg", "frequency": "once daily"},
            ],
            "hyperlipidemia": [
                {"name": "Atorvastatin", "dosage": "20mg", "frequency": "once daily"},
            ],
            "heart_disease": [
                {"name": "Aspirin", "dosage": "81mg", "frequency": "once daily"},
            ],
        }
        
        # ICD-10 codes
        self.diagnoses = {
            "diabetes": ["E11.9", "E11.65"],
            "hypertension": ["I10"],
            "hyperlipidemia": ["E78.5"],
            "heart_disease": ["I25.10"],
            "obesity": ["E66.9"],
        }
        
        # Census variable definitions (using B tables only - all from same endpoint)
        self.census_variables = {
            # Population
            "B01003_001E": "total_population",
            # Income / Poverty
            "B19013_001E": "median_household_income",
            "B17001_001E": "population_for_poverty_status",
            "B17001_002E": "population_below_poverty",
            # Education (population 25+)
            "B15003_001E": "population_25_plus_for_education",
            "B15003_022E": "bachelors_degree_or_higher_count",
            # Housing
            "B25003_002E": "owner_occupied_units",
            "B25003_003E": "renter_occupied_units",
            # Rent burden
            "B25070_001E": "renter_households_total",
            "B25070_008E": "renter_households_rent_over_35pct",
            # Vehicle / Transport
            "B08201_002E": "households_no_vehicle",
            "B08301_010E": "workers_commute_public_transport",
            # Race / Ethnicity (using B02 and B03 tables instead of DP05)
            "B02001_002E": "white_alone_count",
            "B02001_003E": "black_alone_count",
            "B03001_003E": "hispanic_latino_origin_count",
        }
    
    async def get_county_from_zip(self, zip_code: str) -> Dict[str, str]:
        """Get state and county FIPS codes from ZIP code using database"""
        county_info = await self.census_db.get_county_from_zip(zip_code)
        
        if not county_info:
            raise Exception(f"No county mapping found for ZIP code {zip_code}")
        
        return county_info
    
    async def get_sahie_data(self, state_fips: str, county_fips: str) -> Dict[str, Any]:
        """Fetch Small Area Health Insurance Estimates (SAHIE) data from database"""
        sahie_data = await self.census_db.get_sahie_data(state_fips, county_fips)
        
        if not sahie_data:
            logger.warning(f"No SAHIE data found for county {state_fips}-{county_fips}")
            return {}
        
        return sahie_data
    
    async def get_sahie_data_old_api_version(self, state_fips: str, county_fips: str) -> Dict[str, Any]:
        """OLD VERSION - Fetch Small Area Health Insurance Estimates (SAHIE) data via API (deprecated)"""
        
        # SAHIE variables
        # NIC_PT = Number Insured in demographic group, estimate, percent
        # NUI_PT = Number Uninsured in demographic group, estimate, percent
        # AGECAT: 0=All ages, 1=0-18, 2=19-64, 3=65+, 4=40-64, 5=50-64
        # SEXCAT: 0=Both sexes, 1=Male, 2=Female
        # IPRCAT: 0=All incomes, 1=<138% FPL, 2=138-400% FPL, 3=>400% FPL
        
        sahie_year = "2022"  # Latest available year
        sahie_url = "https://api.census.gov/data/timeseries/healthins/sahie"
        
        # Get overall uninsured rate (all ages, both sexes, all incomes)
        params = {
            "get": "NAME,NIC_PT,NUI_PT,PCTIC_PT,PCTUI_PT",
            "for": f"county:{county_fips}",
            "in": f"state:{state_fips}",
            "time": sahie_year,
            "AGECAT": "0",  # All ages
            "SEXCAT": "0",  # Both sexes
            "IPRCAT": "0",  # All income levels
            "key": self.census_api_key
        }
        
        async with httpx.AsyncClient(timeout=600) as client:
            resp = await client.get(sahie_url, params=params)
        
        if resp.status_code != 200:
            # SAHIE data might not be available, return None instead of error
            return None
        
        try:
            arr = resp.json()
            if len(arr) < 2:
                return None
            
            header, values = arr[0], arr[1]
            raw = dict(zip(header, values))
            
            return {
                "county_name": raw.get("NAME"),
                "insured_count": float(raw.get("NIC_PT", 0)),
                "uninsured_count": float(raw.get("NUI_PT", 0)),
                "insured_percentage": float(raw.get("PCTIC_PT", 0)),
                "uninsured_percentage": float(raw.get("PCTUI_PT", 0)),
                "year": sahie_year
            }
        except (ValueError, KeyError) as e:
            return None
    
    async def get_saipe_data(self, state_fips: str, county_fips: str) -> Dict[str, Any]:
        """Fetch Small Area Income and Poverty Estimates (SAIPE) data for a county"""
        
        # Fetch from database instead of API
        saipe_data = await self.census_db.get_saipe_data(state_fips, county_fips)
        
        if not saipe_data:
            logger.warning(f"No SAIPE data found for county {state_fips}-{county_fips}")
            return None
        
        # Map database fields to expected format (add 'year' field for compatibility)
        result = {
            **saipe_data,
            "year": saipe_data.get("data_year", "2022")
        }
        return result
    
    async def get_cre_data(self, state_fips: str, county_fips: str, tract: Optional[str] = None) -> Dict[str, Any]:
        """Fetch Community Resilience Estimates (CRE) data from database"""
        cre_data = await self.census_db.get_cre_data(state_fips, county_fips)
        
        if not cre_data:
            logger.warning(f"No CRE data found for county {state_fips}-{county_fips}")
            return None
        
        # Map database fields to expected format (add 'year' field for compatibility)
        result = {
            **cre_data,
            "year": cre_data.get("data_year", "2023")
        }
        return result
    
    async def get_zbp_data(self, zip_code: str) -> Dict[str, Any]:
        """Fetch ZIP Code Business Patterns (ZBP) data from database"""
        zbp_data = await self.census_db.get_zbp_data(zip_code)
        
        if not zbp_data:
            logger.warning(f"No ZBP data found for ZIP {zip_code}")
            return None
        
        # Map database fields to expected format for backward compatibility
        # The enrichment service expects a specific structure with facilities and access_levels
        healthcare_count = (zbp_data.get("ambulatory_health_establishments", 0) or 0) + (zbp_data.get("hospital_establishments", 0) or 0)
        pharmacy_count = zbp_data.get("pharmacy_establishments", 0) or 0
        grocery_count = zbp_data.get("grocery_establishments", 0) or 0
        
        # Use pre-calculated access levels from database (already determined during batch enrichment)
        healthcare_access = zbp_data.get("healthcare_access", "unknown")
        pharmacy_access = zbp_data.get("pharmacy_access", "unknown")
        food_access = zbp_data.get("food_access", "unknown")
        
        return {
            "zip_code": zbp_data.get("zip_code"),
            "facilities": {
                "ambulatory_health_services": {
                    "establishments": zbp_data.get("ambulatory_health_establishments", 0) or 0,
                    "employees": zbp_data.get("ambulatory_health_employees", 0) or 0,
                    "naics_code": "621",
                    "description": "Ambulatory Health Care Services"
                },
                "hospitals": {
                    "establishments": zbp_data.get("hospital_establishments", 0) or 0,
                    "employees": 0,
                    "naics_code": "622",
                    "description": "Hospitals"
                },
                "pharmacies": {
                    "establishments": pharmacy_count,
                    "employees": 0,
                    "naics_code": "446110",
                    "description": "Pharmacies and Drug Stores"
                },
                "grocery_stores": {
                    "establishments": grocery_count,
                    "employees": 0,
                    "naics_code": "4451",
                    "description": "Grocery Stores"
                }
            },
            "totals": {
                "healthcare_facilities": healthcare_count,
                "pharmacies": pharmacy_count,
                "grocery_stores": grocery_count
            },
            "access_levels": {
                "healthcare_facility_access": healthcare_access,
                "pharmacy_access": pharmacy_access,
                "food_access": food_access
            },
            "year": zbp_data.get("data_year", "2023")
        }
    
    async def get_zbp_data_old_api_version(self, zip_code: str) -> Dict[str, Any]:
        """OLD VERSION - Fetch ZBP data via API (deprecated)"""
        # ZBP provides business establishment counts by NAICS industry code
        # Healthcare-relevant NAICS codes:
        # 621 - Ambulatory Health Care Services (clinics, doctors)
        # 6211 - Offices of Physicians
        # 622 - Hospitals
        # 6221 - General Medical and Surgical Hospitals
        # 623 - Nursing and Residential Care Facilities
        # 446110 - Pharmacies and Drug Stores
        # 4451 - Grocery Stores (food access proxy)
        
        zbp_year = "2023"  # Latest available year
        zbp_url = f"https://api.census.gov/data/{zbp_year}/cbp"
        
        healthcare_facilities = {}
        
        # Define NAICS codes to fetch
        naics_codes = {
            "621": "ambulatory_health_services",  # Clinics, doctors offices
            "622": "hospitals",  # Hospitals
            "446110": "pharmacies",  # Pharmacies and drug stores
            "4451": "grocery_stores"  # Grocery stores (food access)
        }
        
        try:
            async with httpx.AsyncClient(timeout=600) as client:
                for naics_code, facility_type in naics_codes.items():
                    params = {
                        "get": "NAME,ESTAB,EMP,NAICS2017_LABEL",
                        "for": f"zipcode:{zip_code}",
                        "NAICS2017": naics_code,
                        "key": self.census_api_key
                    }
                    
                    resp = await client.get(zbp_url, params=params)
                    
                    if resp.status_code == 200:
                        try:
                            arr = resp.json()
                            if len(arr) >= 2:
                                header, values = arr[0], arr[1]
                                raw = dict(zip(header, values))
                                
                                estab = raw.get("ESTAB")
                                emp = raw.get("EMP")
                                
                                healthcare_facilities[facility_type] = {
                                    "establishments": int(estab) if estab and estab != "N" else 0,
                                    "employees": int(emp) if emp and emp != "N" else 0,
                                    "naics_code": naics_code,
                                    "description": raw.get("NAICS2017_LABEL", "")
                                }
                        except (ValueError, KeyError, IndexError):
                            healthcare_facilities[facility_type] = {
                                "establishments": 0,
                                "employees": 0,
                                "naics_code": naics_code,
                                "description": ""
                            }
            
            # Calculate totals and access scores
            total_healthcare = sum(
                f.get("establishments", 0) 
                for k, f in healthcare_facilities.items() 
                if k in ["ambulatory_health_services", "hospitals"]
            )
            total_pharmacies = healthcare_facilities.get("pharmacies", {}).get("establishments", 0)
            total_grocery = healthcare_facilities.get("grocery_stores", {}).get("establishments", 0)
            
            # Determine access levels
            if total_healthcare >= 5:
                healthcare_access = "high"
            elif total_healthcare >= 2:
                healthcare_access = "moderate"
            else:
                healthcare_access = "limited"
            
            if total_pharmacies >= 3:
                pharmacy_access = "high"
            elif total_pharmacies >= 1:
                pharmacy_access = "moderate"
            else:
                pharmacy_access = "limited"
            
            if total_grocery >= 2:
                food_access = "adequate"
            elif total_grocery >= 1:
                food_access = "limited"
            else:
                food_access = "food_desert"
            
            return {
                "zip_code": zip_code,
                "facilities": healthcare_facilities,
                "totals": {
                    "healthcare_facilities": total_healthcare,
                    "pharmacies": total_pharmacies,
                    "grocery_stores": total_grocery
                },
                "access_levels": {
                    "healthcare_facility_access": healthcare_access,
                    "pharmacy_access": pharmacy_access,
                    "food_access": food_access
                },
                "year": zbp_year
            }
            
        except Exception as e:
            # ZBP data might not be available for all ZIPs
            return None
    
    async def get_census_data(self, zip_code: str) -> Dict[str, Any]:
        """Fetch Census ACS data from database"""
        acs_data = await self.census_db.get_acs_data(zip_code)
        
        if not acs_data:
            raise Exception(
                f"ZIP code {zip_code} not found in Census data. "
                "This may be a PO Box only ZIP, military base, or area without residential population. "
                "Try a different ZIP code with residential areas."
            )
        
        # Map database fields to expected format (friendly names)
        result = {
            "total_population": acs_data.get("total_population"),
            "median_household_income": acs_data.get("median_household_income"),
            "population_for_poverty_status": acs_data.get("population_for_poverty_status"),
            "population_below_poverty": acs_data.get("population_below_poverty"),
            "population_25_plus_for_education": acs_data.get("population_25_plus_for_education"),
            "bachelors_degree_or_higher_count": acs_data.get("bachelors_degree_or_higher_count"),
            "owner_occupied_units": acs_data.get("owner_occupied_units"),
            "renter_occupied_units": acs_data.get("renter_occupied_units"),
            "renter_households_total": acs_data.get("renter_households_total"),
            "renter_households_rent_over_35pct": acs_data.get("renter_households_rent_over_35pct"),
            "households_no_vehicle": acs_data.get("households_no_vehicle"),
            "workers_commute_public_transport": acs_data.get("workers_commute_public_transport"),
            "white_alone_count": acs_data.get("white_alone_count"),
            "black_alone_count": acs_data.get("black_alone_count"),
            "hispanic_latino_origin_count": acs_data.get("hispanic_latino_origin_count"),
            "_data_source": f"Cached Database - ACS {acs_data.get('data_year', '2022')}"
        }
        
        return result
    
    def calculate_derived_metrics(self, census_data: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate derived metrics from Census data"""
        
        metrics = {}
        
        # Poverty rate - handle None values from Census suppression
        pop_for_pov = census_data.get("population_for_poverty_status") or 0
        below_pov = census_data.get("population_below_poverty") or 0
        if pop_for_pov and pop_for_pov > 0 and below_pov is not None:
            metrics["poverty_rate_pct"] = round(100 * below_pov / pop_for_pov, 2)
        else:
            metrics["poverty_rate_pct"] = 0
        
        # Owner vs renter
        own = census_data.get("owner_occupied_units", 0) or 0
        rent = census_data.get("renter_occupied_units", 0) or 0
        total_hh = own + rent
        if total_hh > 0:
            metrics["pct_owner_occupied"] = round(100 * own / total_hh, 2)
            metrics["pct_renter_occupied"] = round(100 * rent / total_hh, 2)
        
        # Rent burden
        rent_tot = census_data.get("renter_households_total")
        rent_burdened = census_data.get("renter_households_rent_over_35pct")
        if rent_tot and rent_burdened is not None:
            metrics["pct_rent_burdened_renters"] = round(100 * rent_burdened / rent_tot, 2)
        
        # Education level
        pop_25_plus = census_data.get("population_25_plus_for_education")
        bachelors_plus = census_data.get("bachelors_degree_or_higher_count")
        if pop_25_plus and bachelors_plus is not None:
            metrics["pct_bachelors_or_higher"] = round(100 * bachelors_plus / pop_25_plus, 2)
        
        # No vehicle households
        no_veh = census_data.get("households_no_vehicle")
        if no_veh is not None:
            metrics["households_no_vehicle_count"] = no_veh
        
        return metrics
    
    def get_area_health_statistics(self, census_data: Dict[str, Any], zbp_data: Optional[Dict[str, Any]] = None, 
                                   sahie_data: Optional[Dict[str, Any]] = None, 
                                   saipe_data: Optional[Dict[str, Any]] = None,
                                   cre_data: Optional[Dict[str, Any]] = None,
                                   geo_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Get area-level health risk factors for medication adherence using all available data sources"""
        
        metrics = self.calculate_derived_metrics(census_data)
        
        # Determine risk factors based on area data
        poverty_rate = metrics.get("poverty_rate_pct", 0) or 0
        median_income = census_data.get("median_household_income") or 0  # Handle Census sentinel values (None)
        no_vehicle = census_data.get("households_no_vehicle", 0) or 0
        education_pct = metrics.get("pct_bachelors_or_higher", 0)
        total_pop = census_data.get("total_population", 0)
        
        # MEDICATION ADHERENCE RISK SCORING
        # Focus on barriers that prevent patients from taking medications correctly
        
        adherence_risk_score = 0
        risk_factors = []
        
        # NEW: Calculate rural isolation score from geographic data
        rural_isolation_score = None
        if geo_data:
            area_sq_km = geo_data.get("area_sq_km", 0)
            if total_pop and total_pop > 0 and area_sq_km and area_sq_km > 0:
                rural_isolation_score = self.census_db.calculate_rural_isolation_score(total_pop, area_sq_km)
        
        # 0. RURAL/GEOGRAPHIC ISOLATION - Critical for pharmacy access (NEW FACTOR)
        if rural_isolation_score is not None:
            if rural_isolation_score >= 70:
                adherence_risk_score += 4
                risk_factors.append(f"Very rural/isolated area (isolation score: {rural_isolation_score}) - significant pharmacy distance barrier")
            elif rural_isolation_score >= 50:
                adherence_risk_score += 3
                risk_factors.append(f"Rural area (isolation score: {rural_isolation_score}) - pharmacy access challenges")
            elif rural_isolation_score >= 40:
                adherence_risk_score += 2
                risk_factors.append(f"Semi-rural area (isolation score: {rural_isolation_score}) - some access barriers")
            elif rural_isolation_score >= 25:
                adherence_risk_score += 1
                risk_factors.append(f"Suburban area (isolation score: {rural_isolation_score})")
            # Urban areas (< 25) don't add risk points
        
        # 1. POVERTY - Can't afford medications (CRITICAL)
        if poverty_rate > 30:
            adherence_risk_score += 4
            risk_factors.append(f"Extreme poverty ({poverty_rate:.1f}%) - high medication cost barriers")
        elif poverty_rate > 20:
            adherence_risk_score += 3
            risk_factors.append(f"High poverty ({poverty_rate:.1f}%) - medication cost concerns")
        elif poverty_rate > 15:
            adherence_risk_score += 2
            risk_factors.append(f"Moderate poverty ({poverty_rate:.1f}%) - some cost barriers")
        elif poverty_rate > 10:
            adherence_risk_score += 1
            risk_factors.append(f"Elevated poverty ({poverty_rate:.1f}%)")
        
        # 2. INCOME - Direct medication affordability
        if median_income < 25000:
            adherence_risk_score += 3
            risk_factors.append(f"Very low income (${median_income:,}) - severe affordability issues")
        elif median_income < 40000:
            adherence_risk_score += 2
            risk_factors.append(f"Low income (${median_income:,}) - affordability concerns")
        elif median_income < 60000:
            adherence_risk_score += 1
            risk_factors.append(f"Below-median income (${median_income:,})")
        
        # 3. PHARMACY ACCESS - Can't fill prescriptions (CRITICAL for adherence)
        if zbp_data:
            pharmacy_count = zbp_data.get("totals", {}).get("pharmacies", 0)
            pharmacy_access = zbp_data.get("access_levels", {}).get("pharmacy_access", "unknown")
            
            if pharmacy_access == "limited" or pharmacy_count == 0:
                adherence_risk_score += 4
                risk_factors.append(f"Pharmacy desert ({pharmacy_count} pharmacies) - major access barrier")
            elif pharmacy_access == "moderate":
                adherence_risk_score += 1
                risk_factors.append(f"Limited pharmacy access ({pharmacy_count} pharmacies)")
        
        # 4. HEALTHCARE FACILITY ACCESS - Can't get prescriptions/refills
        if zbp_data:
            healthcare_count = zbp_data.get("totals", {}).get("healthcare_facilities", 0)
            healthcare_access = zbp_data.get("access_levels", {}).get("healthcare_facility_access", "unknown")
            
            if healthcare_access == "limited" or healthcare_count == 0:
                adherence_risk_score += 2
                risk_factors.append(f"Healthcare desert ({healthcare_count} facilities) - prescription access issues")
            elif healthcare_access == "moderate":
                adherence_risk_score += 1
        
        # 5. TRANSPORTATION - Can't get to pharmacy/appointments
        # Context-aware: high no-vehicle rate in dense urban areas is NOT a barrier
        total_households = census_data.get("owner_occupied_units", 0) + census_data.get("renter_occupied_units", 0)
        workers_transit = census_data.get("workers_commute_public_transport", 0)
        
        # Check if this is a transit-rich urban area
        is_transit_rich = False
        if total_pop > 10000 and workers_transit > 0:
            transit_pct = (workers_transit / total_pop) * 100
            if transit_pct > 10:  # >10% use transit = urban area with good transit
                is_transit_rich = True
        
        # Check if facilities are nearby (high density)
        has_nearby_facilities = False
        if zbp_data:
            pharmacy_count = zbp_data.get("totals", {}).get("pharmacies", 0)
            healthcare_count = zbp_data.get("totals", {}).get("healthcare_facilities", 0)
            if pharmacy_count >= 5 and healthcare_count >= 20:
                has_nearby_facilities = True
        
        if total_households > 0 and no_vehicle > 0:
            no_vehicle_pct = (no_vehicle / total_households) * 100
            
            # Only count as barrier if NOT in transit-rich area with nearby facilities
            if not (is_transit_rich and has_nearby_facilities):
                if no_vehicle_pct > 30:
                    adherence_risk_score += 3
                    risk_factors.append(f"Severe transportation barriers ({no_vehicle_pct:.1f}% no vehicle)")
                elif no_vehicle_pct > 15:
                    adherence_risk_score += 2
                    risk_factors.append(f"Transportation challenges ({no_vehicle_pct:.1f}% no vehicle)")
                elif no_vehicle_pct > 5:
                    adherence_risk_score += 1
                    risk_factors.append(f"Some transportation barriers ({no_vehicle_pct:.1f}% no vehicle)")
            else:
                # Urban area with good transit and nearby facilities
                risk_factors.append(f"Urban transit-rich area ({no_vehicle_pct:.1f}% no vehicle, {workers_transit} transit users) - NOT a barrier")
        
        # 6. HEALTH LITERACY - Can't understand medication instructions
        if education_pct < 10:
            adherence_risk_score += 3
            risk_factors.append(f"Very low education ({education_pct:.1f}% college) - health literacy concerns")
        elif education_pct < 20:
            adherence_risk_score += 2
            risk_factors.append(f"Low education ({education_pct:.1f}% college) - adherence instruction challenges")
        elif education_pct < 30:
            adherence_risk_score += 1
            risk_factors.append(f"Below-average education ({education_pct:.1f}% college)")
        
        # 7. FOOD ACCESS - Can't take medications with food
        if zbp_data:
            food_access = zbp_data.get("access_levels", {}).get("food_access", "unknown")
            grocery_count = zbp_data.get("totals", {}).get("grocery_stores", 0)
            
            if food_access == "food_desert" or grocery_count == 0:
                adherence_risk_score += 2
                risk_factors.append(f"Food desert ({grocery_count} grocery stores) - medication-food interaction issues")
            elif food_access == "limited":
                adherence_risk_score += 1
        
        # 8. HEALTH INSURANCE (from SAHIE county data) - Can't afford medications without insurance
        if sahie_data:
            county_uninsured_pct = sahie_data.get("uninsured_percentage", 0)
            if county_uninsured_pct > 20:
                adherence_risk_score += 3
                risk_factors.append(f"Very high uninsured rate ({county_uninsured_pct}% county) - major affordability barrier")
            elif county_uninsured_pct > 15:
                adherence_risk_score += 2
                risk_factors.append(f"High uninsured rate ({county_uninsured_pct}% county) - cost concerns")
            elif county_uninsured_pct > 10:
                adherence_risk_score += 1
                risk_factors.append(f"Elevated uninsured rate ({county_uninsured_pct}% county)")
        
        # 9. COUNTY POVERTY (from SAIPE) - More accurate than ACS for county-level
        # Use SAIPE data if available and different from ZIP-level
        if saipe_data:
            county_poverty_pct = saipe_data.get("poverty_rate_pct", 0)
            county_median_income = saipe_data.get("median_household_income", 0)
            
            # Only add if significantly different from ZIP-level (indicates ZIP may be outlier)
            if abs(county_poverty_pct - poverty_rate) > 5:
                if county_poverty_pct > 25:
                    adherence_risk_score += 2
                    risk_factors.append(f"High county poverty ({county_poverty_pct}% vs {poverty_rate:.1f}% ZIP) - area economic distress")
                elif county_poverty_pct > 15 and county_poverty_pct > poverty_rate:
                    adherence_risk_score += 1
                    risk_factors.append(f"ZIP better than county average ({county_poverty_pct}% county vs {poverty_rate:.1f}% ZIP)")
        
        # 10. COMMUNITY VULNERABILITY (from CRE) - Social determinant risk
        if cre_data:
            vulnerability_score = cre_data.get("vulnerability_score", 0)
            high_vuln_pct = cre_data.get("three_plus_components_pct", 0)
            
            # CRE measures multiple vulnerability factors (unemployment, disability, poverty, language, etc.)
            if vulnerability_score > 0.7 or high_vuln_pct > 30:
                adherence_risk_score += 3
                risk_factors.append(f"High community vulnerability (score: {vulnerability_score:.2f}, {high_vuln_pct:.1f}% high-risk) - multiple SDOH barriers")
            elif vulnerability_score > 0.5 or high_vuln_pct > 20:
                adherence_risk_score += 2
                risk_factors.append(f"Moderate community vulnerability (score: {vulnerability_score:.2f}) - some SDOH barriers")
            elif vulnerability_score > 0.3 or high_vuln_pct > 10:
                adherence_risk_score += 1
                risk_factors.append(f"Elevated community vulnerability (score: {vulnerability_score:.2f})")
        
        # 11. SMALL POPULATION DATA RELIABILITY
        if total_pop < 500:
            risk_factors.append(f"Small population ({total_pop}) - data may be unreliable")
        
        # DETERMINE MEDICATION ADHERENCE RISK LEVEL
        # Adjusted thresholds for expanded scoring (now up to ~30 points possible with rural isolation)
        if adherence_risk_score >= 15:
            adherence_risk_level = "critical"
        elif adherence_risk_score >= 10:
            adherence_risk_level = "high"
        elif adherence_risk_score >= 6:
            adherence_risk_level = "medium"
        else:
            adherence_risk_level = "low"
        
        return {
            "area_risk_level": adherence_risk_level,
            "area_risk_score": adherence_risk_score,
            "medication_adherence_risk_factors": risk_factors,
            "poverty_rate": poverty_rate,
            "median_household_income": median_income,
            "education_level": education_pct,
            "transportation_challenges": no_vehicle > 0,
            "rural_isolation_score": rural_isolation_score,
            "geographic_risk_level": "very_rural" if rural_isolation_score and rural_isolation_score >= 70 else
                                     "rural" if rural_isolation_score and rural_isolation_score >= 40 else
                                     "suburban" if rural_isolation_score and rural_isolation_score >= 20 else
                                     "urban" if rural_isolation_score else "unknown",
            **metrics
        }
    
    def calculate_insurance_analytics(self, census_data: Dict[str, Any], 
                                     sahie_data: Optional[Dict[str, Any]] = None,
                                     saipe_data: Optional[Dict[str, Any]] = None,
                                     cre_data: Optional[Dict[str, Any]] = None,
                                     zbp_data: Optional[Dict[str, Any]] = None,
                                     area_risk: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Calculate insurance-specific analytics and risk predictions"""
        
        analytics = {
            "utilization_likelihood": {},
            "cost_predictions": {},
            "intervention_recommendations": {},
            "care_gap_risks": {},
            "population_segmentation": {},
            "predictive_insights": {}
        }
        
        # Get base metrics - handle Census sentinel values (None for suppressed data)
        zip_median_income = census_data.get("median_household_income") or 0
        zip_poverty_rate = (census_data.get("population_below_poverty") or 0) / max(census_data.get("population_for_poverty_status") or 1, 1) * 100
        education_pct = ((census_data.get("bachelors_degree_or_higher_count") or 0) / max(census_data.get("population_25_plus_for_education") or 1, 1)) * 100
        
        county_median_income = (saipe_data.get("median_household_income") or 0) if saipe_data else 0
        county_poverty_rate = saipe_data.get("poverty_rate_pct", 0) if saipe_data else 0
        county_uninsured_pct = sahie_data.get("uninsured_percentage", 0) if sahie_data else 0
        vulnerability_score = cre_data.get("vulnerability_score", 0) if cre_data else 0
        
        pharmacy_count = zbp_data.get("totals", {}).get("pharmacies", 0) if zbp_data else 0
        healthcare_count = zbp_data.get("totals", {}).get("healthcare_facilities", 0) if zbp_data else 0
        
        adherence_risk_score = area_risk.get("area_risk_score", 0) if area_risk else 0
        adherence_risk_level = area_risk.get("area_risk_level", "unknown") if area_risk else "unknown"
        
        # 1. UTILIZATION LIKELIHOOD (Predicts ER visits, preventive care, specialist visits)
        er_visit_likelihood = "low"
        er_visit_score = 0
        
        # Detect affluent suburban area (high income + homeownership, low facilities)
        is_affluent_suburb = (zip_median_income > 100000 and 
                             census_data.get("owner_occupied_units", 0) / max(census_data.get("owner_occupied_units", 0) + census_data.get("renter_occupied_units", 1), 1) > 0.75)
        
        # High poverty + no primary care access = high ER use (unless affluent suburb)
        if not is_affluent_suburb:
            if county_poverty_rate > 15 and healthcare_count < 10:
                er_visit_score += 3
            elif county_poverty_rate > 10 or healthcare_count < 20:
                er_visit_score += 1
        
        # Pharmacy desert = medication non-adherence = complications = ER
        # BUT affluent suburbs have access elsewhere (drive to nearby areas)
        if pharmacy_count == 0:
            if not is_affluent_suburb:
                er_visit_score += 2
            else:
                er_visit_score += 1  # Still a minor inconvenience
            
        # Community vulnerability = multiple barriers
        if vulnerability_score > 0.6:
            er_visit_score += 2
        elif vulnerability_score > 0.4:
            er_visit_score += 1
        
        if er_visit_score >= 5:
            er_visit_likelihood = "very_high"
        elif er_visit_score >= 3:
            er_visit_likelihood = "high"
        elif er_visit_score >= 1:
            er_visit_likelihood = "moderate"
        
        # Preventive care likelihood (inverse of barriers)
        preventive_care_score = 0
        if education_pct > 40:
            preventive_care_score += 2
        if zip_median_income > 80000:
            preventive_care_score += 2
        
        # Facility access matters - can't get preventive care with no facilities
        # UNLESS it's an affluent suburb where people drive to nearby areas
        if healthcare_count > 30:
            preventive_care_score += 2
        elif healthcare_count > 10:
            preventive_care_score += 1
        elif healthcare_count == 0:
            if is_affluent_suburb:
                preventive_care_score += 1  # Has resources to access nearby facilities
            else:
                preventive_care_score -= 2  # True healthcare desert
        
        if county_uninsured_pct < 10:
            preventive_care_score += 1
            
        preventive_care_likelihood = "high" if preventive_care_score >= 4 else "moderate" if preventive_care_score >= 2 else "low"
        
        # Build context-aware reasoning
        area_context = "Affluent suburban area - residents travel to nearby facilities" if is_affluent_suburb else "Standard residential area"
        
        analytics["utilization_likelihood"] = {
            "emergency_room_visits": {
                "likelihood": er_visit_likelihood,
                "score": er_visit_score,
                "reasoning": f"Based on poverty ({county_poverty_rate:.1f}%), access ({healthcare_count} facilities, {pharmacy_count} pharmacies), vulnerability ({vulnerability_score:.2f}). {area_context}."
            },
            "preventive_care_visits": {
                "likelihood": preventive_care_likelihood,
                "score": preventive_care_score,
                "reasoning": f"Based on education ({education_pct:.1f}%), income (${zip_median_income:,}), facility access ({healthcare_count}). {area_context}."
            },
            "specialist_referrals": {
                "likelihood": "high" if (healthcare_count > 40 or is_affluent_suburb) and zip_median_income > 100000 else "moderate" if healthcare_count > 20 else "low",
                "reasoning": f"Based on income (${zip_median_income:,}), education ({education_pct:.1f}%), and access ({healthcare_count} facilities). {'Higher utilization in affluent areas' if is_affluent_suburb or zip_median_income > 100000 else 'Lower utilization due to cost barriers and access patterns'}."
            }
        }
        
        # 2. COST PREDICTIONS
        expected_annual_cost_multiplier = 1.0
        cost_factors = []
        
        # Non-adherence leads to complications and higher costs
        if adherence_risk_level == "critical":
            expected_annual_cost_multiplier *= 2.5
            cost_factors.append("Critical medication adherence risk (+150% cost)")
        elif adherence_risk_level == "high":
            expected_annual_cost_multiplier *= 1.8
            cost_factors.append("High medication adherence risk (+80% cost)")
        elif adherence_risk_level == "medium":
            expected_annual_cost_multiplier *= 1.3
            cost_factors.append("Medium medication adherence risk (+30% cost)")
        
        # ER visits are expensive
        if er_visit_likelihood in ["high", "very_high"]:
            expected_annual_cost_multiplier *= 1.4
            cost_factors.append(f"{er_visit_likelihood.title()} ER visit risk (+40% cost)")
        
        # Pharmacy desert = delayed care = complications (but not for affluent areas)
        if pharmacy_count == 0 and not is_affluent_suburb:
            expected_annual_cost_multiplier *= 1.2
            cost_factors.append("Pharmacy desert - delayed medication access (+20% cost)")
        
        analytics["cost_predictions"] = {
            "expected_cost_multiplier": round(expected_annual_cost_multiplier, 2),
            "cost_category": "very_high" if expected_annual_cost_multiplier > 2.0 else "high" if expected_annual_cost_multiplier > 1.5 else "moderate" if expected_annual_cost_multiplier > 1.2 else "average",
            "contributing_factors": cost_factors,
            "estimated_pmpm_adjustment": f"+{round((expected_annual_cost_multiplier - 1) * 100)}%" if expected_annual_cost_multiplier > 1 else "baseline"
        }
        
        # 3. INTERVENTION RECOMMENDATIONS (What insurance should do)
        interventions = []
        priority_level = "standard"
        
        # Only recommend pharmacy access program if true barrier (not affluent suburbs)
        if pharmacy_count == 0 and not is_affluent_suburb:
            interventions.append({
                "intervention": "Pharmacy Access Program",
                "priority": "high",
                "description": "Partner with mail-order pharmacies or mobile pharmacy services",
                "expected_impact": "Reduce medication non-adherence by 30-40%",
                "estimated_roi": "3:1 (save $3 for every $1 spent)"
            })
            priority_level = "high"
        
        if er_visit_likelihood in ["high", "very_high"]:
            interventions.append({
                "intervention": "Care Coordination Program",
                "priority": "high",
                "description": "Assign care manager, 24/7 nurse hotline, urgent care partnerships",
                "expected_impact": "Reduce ER visits by 25-35%",
                "estimated_roi": "4:1"
            })
            priority_level = "high"
        
        if adherence_risk_score >= 10:
            interventions.append({
                "intervention": "Medication Adherence Support",
                "priority": "high",
                "description": "Medication synchronization, refill reminders, copay assistance",
                "expected_impact": "Improve adherence by 20-30%",
                "estimated_roi": "5:1"
            })
        
        if county_uninsured_pct > 15:
            interventions.append({
                "intervention": "Insurance Enrollment Assistance",
                "priority": "medium",
                "description": "Help eligible residents enroll in coverage, reduce coverage gaps",
                "expected_impact": "Reduce delayed care and acute episodes",
                "estimated_roi": "2:1"
            })
        
        if education_pct < 25 or vulnerability_score > 0.5:
            interventions.append({
                "intervention": "Health Literacy Programs",
                "priority": "medium",
                "description": "Multilingual education materials, community health workers",
                "expected_impact": "Improve preventive care uptake by 15-20%",
                "estimated_roi": "3:1"
            })
        
        if preventive_care_likelihood == "low":
            interventions.append({
                "intervention": "Preventive Care Incentives",
                "priority": "medium",
                "description": "Waive copays for annual physicals, wellness program rewards",
                "expected_impact": "Increase preventive visits by 25%",
                "estimated_roi": "2:1"
            })
        
        analytics["intervention_recommendations"] = {
            "priority_level": priority_level,
            "recommended_interventions": interventions,
            "intervention_count": len(interventions)
        }
        
        # 4. CARE GAP RISKS (Specific clinical gaps likely to exist)
        care_gaps = []
        
        if adherence_risk_level in ["high", "critical"]:
            care_gaps.append({
                "gap": "Medication Adherence",
                "likelihood": "very_high",
                "impact": "High risk of disease progression, complications, hospitalizations"
            })
        
        if preventive_care_likelihood == "low":
            care_gaps.append({
                "gap": "Preventive Screenings",
                "likelihood": "high",
                "impact": "Missed early detection of chronic conditions (diabetes, hypertension, cancer)"
            })
        
        if pharmacy_count == 0 and healthcare_count < 20:
            care_gaps.append({
                "gap": "Chronic Disease Management",
                "likelihood": "high",
                "impact": "Poor control of chronic conditions due to access barriers"
            })
        
        if county_uninsured_pct > 15:
            care_gaps.append({
                "gap": "Continuous Coverage",
                "likelihood": "moderate",
                "impact": "Coverage gaps lead to delayed care and acute exacerbations"
            })
        
        # Calculate overall gap risk considering both count and severity
        has_very_high_gap = any(gap.get("likelihood") == "very_high" for gap in care_gaps)
        analytics["care_gap_risks"] = {
            "identified_gaps": care_gaps,
            "gap_count": len(care_gaps),
            "overall_gap_risk": "high" if (len(care_gaps) >= 3 or has_very_high_gap) else "moderate" if len(care_gaps) >= 2 else "low"
        }
        
        # 5. POPULATION SEGMENTATION (Which risk tier?)
        segment = "standard"
        segment_characteristics = []
        
        if expected_annual_cost_multiplier > 2.0 or adherence_risk_level == "critical":
            segment = "complex_high_risk"
            segment_characteristics = [
                "Requires intensive care management",
                "High touch interventions needed",
                "Predictive model monitoring",
                "Dedicated care coordinator"
            ]
        # Check engaged_well BEFORE rising_risk to avoid misclassifying affluent low-risk areas
        elif zip_median_income > 100000 and preventive_care_likelihood == "high" and adherence_risk_level not in ["high", "critical"]:
            segment = "engaged_well"
            segment_characteristics = [
                "High engagement, low intervention need",
                "Focus on wellness and prevention",
                "Digital health tools",
                "Self-service preferred"
            ]
        elif expected_annual_cost_multiplier > 1.5 or adherence_risk_level == "high":
            segment = "rising_risk"
            segment_characteristics = [
                "Preventive interventions can reduce costs",
                "Targeted outreach programs",
                "Disease management enrollment",
                "Quarterly check-ins"
            ]
        else:
            segment = "moderate_risk"
            segment_characteristics = [
                "Standard care management",
                "Population health programs",
                "Periodic outreach"
            ]
        
        analytics["population_segmentation"] = {
            "segment": segment,
            "characteristics": segment_characteristics,
            "management_strategy": "high_touch" if segment == "complex_high_risk" else "moderate_touch" if segment == "rising_risk" else "low_touch"
        }
        
        # 6. PREDICTIVE INSIGHTS (Future state predictions)
        predictions = []
        
        # Predict hospitalization risk
        hospitalization_risk = 0
        if adherence_risk_score >= 12:
            hospitalization_risk += 3
        if er_visit_likelihood == "very_high":
            hospitalization_risk += 2
        if pharmacy_count == 0 and healthcare_count < 10:
            hospitalization_risk += 2
            
        if hospitalization_risk >= 5:
            predictions.append({
                "prediction": "High Hospitalization Risk (Next 12 Months)",
                "probability": "35-45%",
                "timeframe": "12 months",
                "preventable": "Yes - with medication adherence and access interventions"
            })
        elif hospitalization_risk >= 3:
            predictions.append({
                "prediction": "Moderate Hospitalization Risk (Next 12 Months)",
                "probability": "20-30%",
                "timeframe": "12 months",
                "preventable": "Partially - with care coordination"
            })
        
        # Predict chronic disease progression (requires BOTH poverty AND poor adherence/access)
        # Don't predict for engaged_well populations with good access - poverty alone isn't enough
        if (zip_poverty_rate > 15 or county_poverty_rate > 15) and \
           (adherence_risk_level in ["high", "critical"] or \
            (pharmacy_count == 0 and healthcare_count < 20)):
            predictions.append({
                "prediction": "Chronic Disease Progression",
                "probability": "High",
                "conditions": ["Diabetes complications", "Uncontrolled hypertension", "Heart disease"],
                "preventable": "Yes - with medication adherence and regular monitoring"
            })
        
        # Predict coverage churn
        if county_uninsured_pct > 12:
            predictions.append({
                "prediction": "Coverage Instability Risk",
                "probability": "Moderate-High",
                "impact": "Gaps in coverage lead to deferred care and higher acute costs",
                "mitigation": "Enrollment assistance, auto-renewal programs"
            })
        
        analytics["predictive_insights"] = {
            "predictions": predictions,
            "prediction_count": len(predictions),
            "confidence_level": "high" if sahie_data and saipe_data and cre_data else "moderate"
        }
        
        return analytics
    
    async def enrich_patient_from_zip(
        self,
        zip_code: str,
        age: Optional[int] = None,
        gender: Optional[str] = None,
        include_notes: bool = True
    ) -> Dict[str, Any]:
        """Generate complete patient data from ZIP code"""
        
        # Get Census data
        census_data = await self.get_census_data(zip_code)
        
        # Get enhanced census data (SAHIE, SAIPE, CRE, ZBP)
        sahie_data = None
        saipe_data = None
        cre_data = None
        zbp_data = None
        try:
            county_info = await self.get_county_from_zip(zip_code)
            if county_info and county_info.get("state_fips") and county_info.get("county_fips"):
                # Fetch SAHIE, SAIPE, and CRE data (county-level)
                sahie_data = await self.get_sahie_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                saipe_data = await self.get_saipe_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
                cre_data = await self.get_cre_data(
                    county_info["state_fips"],
                    county_info["county_fips"]
                )
        except Exception as e:
            # County-level data is optional, continue without it if unavailable
            pass
        
        # Get ZBP data (ZIP code level - can fetch independently)
        try:
            zbp_data = await self.get_zbp_data(zip_code)
        except Exception as e:
            # ZBP data is optional
            pass
        
        # Get geographic data for rural isolation scoring (NEW)
        geo_data = None
        try:
            geo_data = await self.census_db.get_geographic_data(zip_code)
        except Exception as e:
            # Geographic data is optional
            pass
        
        # Calculate area statistics with all data sources for medication adherence risk (now includes rural isolation)
        area_stats = self.get_area_health_statistics(census_data, zbp_data, sahie_data, saipe_data, cre_data, geo_data)
        
        # Generate patient ID
        patient_id = f"PT-{str(uuid.uuid4())[:8].upper()}"
        
        # Generate demographics based on area
        demographics = self._generate_demographics_from_area(
            zip_code, census_data, age, gender
        )
        
        # Determine patient risk based on area + demographics
        patient_risk = self._determine_patient_risk(demographics, area_stats)
        
        # Generate clinical data
        medications, adherence = self._generate_medications_and_adherence(patient_risk, area_stats)
        clinical_data = self._generate_clinical_data(patient_risk)
        
        # Generate social determinants from all census data sources
        social_determinants = self._generate_sdoh_from_census(census_data, area_stats, sahie_data, saipe_data, cre_data, zbp_data)
        
        # Generate insurance based on area
        insurance = self._generate_insurance_from_area(demographics, area_stats)
        
        # Generate behavioral data
        behavioral_data = self._generate_behavioral_data(patient_risk, area_stats)
        
        # Notes
        additional_notes = None
        if include_notes:
            additional_notes = self._generate_notes(patient_risk, demographics, area_stats)
        
        # Build data sources list
        data_sources = ["US Census Bureau ACS", "Derived calculations"]
        if sahie_data:
            data_sources.append("SAHIE (Small Area Health Insurance Estimates)")
        if saipe_data:
            data_sources.append("SAIPE (Small Area Income and Poverty Estimates)")
        if cre_data:
            data_sources.append("CRE (Community Resilience Estimates)")
        
        # Add ZBP to data sources if available
        if zbp_data:
            data_sources.append("ZBP (ZIP Code Business Patterns)")
        
        return {
            "patient_id": patient_id,
            "demographics": demographics,
            "current_medications": medications,
            "adherence_history": adherence,
            "clinical_data": clinical_data,
            "social_determinants": social_determinants,
            "insurance": insurance,
            "behavioral_data": behavioral_data,
            "census_data": {
                "zip_code": zip_code,
                "area_statistics": area_stats,
                "raw_census_data": census_data,
                "sahie_data": sahie_data,
                "saipe_data": saipe_data,
                "cre_data": cre_data,
                "zbp_data": zbp_data
            },
            "additional_notes": additional_notes,
            "generated_at": datetime.utcnow().isoformat(),
            "data_sources": data_sources
        }
    
    def _generate_demographics_from_area(
        self,
        zip_code: str,
        census_data: Dict[str, Any],
        age: Optional[int],
        gender: Optional[str]
    ) -> Dict[str, Any]:
        """Generate demographics based on area data"""
        
        # Use provided age or generate based on typical patient age
        if age is None:
            age = random.randint(45, 75)  # Typical chronic disease patient age
        
        # Use provided gender or random
        if gender is None:
            gender = random.choice(["male", "female"])
        
        # Determine primary language based on Hispanic population
        hispanic_pct = 0
        total_pop = census_data.get("total_population", 1)
        hispanic_count = census_data.get("hispanic_latino_origin_count", 0)
        if total_pop and hispanic_count:
            hispanic_pct = 100 * hispanic_count / total_pop
        
        # Higher Hispanic population = higher chance of Spanish
        if random.random() < (hispanic_pct / 100):
            primary_language = "Spanish"
        else:
            primary_language = "English"
        
        # Determine race/ethnicity based on area demographics
        race_options = []
        white_pct = (census_data.get("white_alone_count", 0) or 0) / total_pop * 100
        black_pct = (census_data.get("black_alone_count", 0) or 0) / total_pop * 100
        
        if white_pct > 50:
            race_options.extend(["White"] * 2)
        if black_pct > 20:
            race_options.extend(["African American"])
        if hispanic_pct > 20:
            race_options.extend(["Hispanic"])
        
        if not race_options:
            race_options = ["White", "African American", "Hispanic", "Asian"]
        
        race_ethnicity = random.choice(race_options)
        
        return {
            "age": age,
            "gender": gender,
            "zip_code": zip_code,
            "race_ethnicity": race_ethnicity,
            "primary_language": primary_language,
            "marital_status": random.choice(["single", "married", "divorced", "widowed"]),
            "employment_status": "retired" if age > 65 else random.choice(["employed", "unemployed", "disabled"])
        }
    
    def _determine_patient_risk(
        self,
        demographics: Dict[str, Any],
        area_stats: Dict[str, Any]
    ) -> str:
        """Determine patient risk level based on demographics and area"""
        
        risk_score = 0
        
        # Age factor
        age = demographics["age"]
        if age > 70:
            risk_score += 2
        elif age > 60:
            risk_score += 1
        
        # Area risk
        area_risk = area_stats["area_risk_level"]
        if area_risk == "high":
            risk_score += 2
        elif area_risk == "medium":
            risk_score += 1
        
        # Language barrier
        if demographics["primary_language"] != "English":
            risk_score += 1
        
        # Determine overall risk
        if risk_score >= 4:
            return "high"
        elif risk_score >= 2:
            return "medium"
        else:
            return "low"
    
    def _generate_medications_and_adherence(
        self,
        risk_level: str,
        area_stats: Dict[str, Any]
    ) -> tuple:
        """Generate medications and adherence based on risk"""
        
        # Number of medications
        med_count = {
            "high": random.randint(4, 6),
            "medium": random.randint(2, 4),
            "low": random.randint(1, 2)
        }[risk_level]
        
        # Select conditions
        conditions = random.sample(list(self.medications_by_condition.keys()), min(med_count, len(self.medications_by_condition)))
        
        # Generate medications
        medications = []
        for condition in conditions:
            med = random.choice(self.medications_by_condition[condition]).copy()
            med["route"] = "oral"
            med["indication"] = condition.replace("_", " ").title()
            medications.append(med)
        
        # Generate adherence - influenced by area socioeconomics
        if risk_level == "high" or area_stats["poverty_rate"] > 15:
            pdc_base = random.uniform(35, 55)
        elif risk_level == "medium":
            pdc_base = random.uniform(60, 75)
        else:
            pdc_base = random.uniform(80, 95)
        
        # Generate adherence history
        adherence_history = []
        for med in medications:
            fill_dates = []
            today = datetime.now()
            for i in range(random.randint(3, 6)):
                date = today - timedelta(days=30 * i + random.randint(0, 10))
                fill_dates.append(date.strftime("%Y-%m-%d"))
            fill_dates.sort()
            
            pdc = pdc_base + random.uniform(-5, 5)
            
            adherence_history.append({
                "medication_name": med["name"],
                "fill_dates": fill_dates,
                "days_supply": [30] * len(fill_dates),
                "refill_gaps": [random.randint(0, 15) for _ in range(len(fill_dates) - 1)],
                "mpd_last_30_days": round(pdc + random.uniform(-5, 5), 1),
                "mpd_last_90_days": round(pdc, 1),
                "pdc_last_year": round(pdc, 1)
            })
        
        return medications, adherence_history
    
    def _generate_clinical_data(self, risk_level: str) -> Dict[str, Any]:
        """Generate clinical data based on risk"""
        
        if risk_level == "high":
            num_diagnoses = random.randint(3, 5)
            comorbidities = random.randint(2, 4)
            hospitalizations = random.randint(1, 2)
            er_visits = random.randint(1, 3)
        elif risk_level == "medium":
            num_diagnoses = random.randint(2, 3)
            comorbidities = random.randint(1, 2)
            hospitalizations = random.randint(0, 1)
            er_visits = random.randint(0, 1)
        else:
            num_diagnoses = random.randint(1, 2)
            comorbidities = 0
            hospitalizations = 0
            er_visits = 0
        
        # Select diagnoses
        all_diagnoses = []
        selected_conditions = random.sample(list(self.diagnoses.keys()), min(num_diagnoses, len(self.diagnoses)))
        for condition in selected_conditions:
            all_diagnoses.extend(self.diagnoses[condition])
        
        return {
            "diagnoses": all_diagnoses,
            "comorbidities_count": comorbidities,
            "recent_hospitalizations": hospitalizations,
            "recent_er_visits": er_visits,
            "lab_results": {
                "HbA1c": round(random.uniform(6.5, 9.0), 1) if "diabetes" in selected_conditions else None,
                "blood_pressure": f"{random.randint(120, 150)}/{random.randint(75, 95)}"
            },
            "vital_signs": {
                "blood_pressure": f"{random.randint(115, 145)}/{random.randint(70, 90)}",
                "heart_rate": random.randint(65, 95)
            }
        }
    
    def _generate_sdoh_from_census(
        self,
        census_data: Dict[str, Any],
        area_stats: Dict[str, Any],
        sahie_data: Optional[Dict[str, Any]] = None,
        saipe_data: Optional[Dict[str, Any]] = None,
        cre_data: Optional[Dict[str, Any]] = None,
        zbp_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Generate social determinants from Census data, SAHIE, SAIPE, CRE, and ZBP"""
        
        # Always use ZIP-level data from census_data/area_stats for SDOH classification
        # (SAIPE is county-level and too broad for individual ZIP classification)
        poverty_rate = area_stats.get("poverty_rate", 0) or 0
        median_income = census_data.get("median_household_income") or 60000  # Default if None/suppressed
        
        # Get education from the correct key - try multiple sources
        education_pct = area_stats.get("education_level") or area_stats.get("pct_bachelors_or_higher") or 30
        no_vehicle = area_stats.get("transportation_challenges", False)
        
        # Income level based on median income (more realistic thresholds)
        if median_income < 40000:
            income_level = "low"
        elif median_income < 75000:
            income_level = "middle"
        elif median_income < 125000:
            income_level = "upper_middle"
        else:
            income_level = "high"
        
        # Education level (bachelor's degree or higher percentage)
        if education_pct < 15:
            education_level = "high_school_or_less"
        elif education_pct < 30:
            education_level = "some_college"
        elif education_pct < 50:
            education_level = "bachelor_degree"
        else:
            education_level = "advanced_degree"
        
        # Housing based on ownership rate
        owner_pct = area_stats.get("pct_owner_occupied", 50)
        if owner_pct > 60:
            housing_status = "stable"
        else:
            housing_status = random.choice(["stable", "somewhat_stable"])
        
        # Transportation
        transportation_access = not no_vehicle or random.random() > 0.5
        
        # Food security based on poverty
        if poverty_rate > 20:
            food_security = "low"
        elif poverty_rate > 15:
            food_security = "marginal"
        else:
            food_security = "moderate"
        
        # Health literacy based on education
        if education_pct < 25:
            health_literacy = "limited"
        else:
            health_literacy = "adequate"
        
        # Healthcare access based on insurance coverage (from SAHIE)
        healthcare_access = "unknown"
        if sahie_data:
            uninsured_pct = sahie_data.get("uninsured_percentage", 0)
            if uninsured_pct < 8:
                healthcare_access = "high"
            elif uninsured_pct < 15:
                healthcare_access = "moderate"
            else:
                healthcare_access = "limited"
        
        sdoh = {
            "income_level": income_level,
            "education_level": education_level,
            "housing_status": housing_status,
            "transportation_access": transportation_access,
            "food_security": food_security,
            "social_support": random.choice(["limited", "moderate", "strong"]),
            "health_literacy": health_literacy,
            "healthcare_access": healthcare_access
        }
        
        # Add insurance coverage data from SAHIE if available
        if sahie_data:
            sdoh["health_insurance_coverage"] = {
                "county_uninsured_rate_pct": round(sahie_data.get("uninsured_percentage", 0), 2),
                "county_insured_rate_pct": round(sahie_data.get("insured_percentage", 0), 2),
                "data_year": sahie_data.get("year", "2022"),
                "county_name": sahie_data.get("county_name", "Unknown")
            }
        
        # Add detailed poverty data from SAIPE if available
        if saipe_data:
            sdoh["poverty_estimates"] = {
                "county_poverty_rate_pct": round(saipe_data.get("poverty_rate_pct", 0), 2),
                "county_median_household_income": saipe_data.get("median_household_income", 0),
                "total_poverty_count": saipe_data.get("total_poverty_count", 0),
                "children_under_18_poverty_count": saipe_data.get("children_under_18_poverty_count", 0),
                "children_5_17_poverty_count": saipe_data.get("children_5_17_poverty_count", 0),
                "data_year": saipe_data.get("year", "2023"),
                "county_name": saipe_data.get("county_name", "Unknown")
            }
        
        # Add community resilience/vulnerability data from CRE if available
        if cre_data:
            sdoh["community_vulnerability"] = {
                "vulnerability_score": cre_data.get("vulnerability_score", 0),
                "risk_level": cre_data.get("risk_level", "unknown"),
                "zero_vulnerability_pct": round(cre_data.get("zero_components_pct", 0), 2),
                "moderate_vulnerability_pct": round(cre_data.get("one_two_components_pct", 0), 2),
                "high_vulnerability_pct": round(cre_data.get("three_plus_components_pct", 0), 2),
                "population": cre_data.get("population", 0),
                "data_year": cre_data.get("year", "2023"),
                "county_name": cre_data.get("county_name", "Unknown")
            }
        
        # Add healthcare facility access data from ZBP if available
        if zbp_data:
            access_levels = zbp_data.get("access_levels", {})
            totals = zbp_data.get("totals", {})
            
            # Override healthcare_access and food_security with ZBP data if available
            if access_levels.get("healthcare_facility_access"):
                sdoh["healthcare_access"] = access_levels["healthcare_facility_access"]
            if access_levels.get("food_access") == "food_desert":
                sdoh["food_security"] = "low"
            elif access_levels.get("food_access") == "limited":
                sdoh["food_security"] = "marginal"
            
            sdoh["facility_access"] = {
                "healthcare_facilities_count": totals.get("healthcare_facilities", 0),
                "pharmacies_count": totals.get("pharmacies", 0),
                "grocery_stores_count": totals.get("grocery_stores", 0),
                "healthcare_facility_access": access_levels.get("healthcare_facility_access", "unknown"),
                "pharmacy_access": access_levels.get("pharmacy_access", "unknown"),
                "food_store_access": access_levels.get("food_access", "unknown"),
                "data_year": zbp_data.get("year", "2023")
            }
        
        return sdoh
    
    def _generate_insurance_from_area(
        self,
        demographics: Dict[str, Any],
        area_stats: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate insurance based on age and area"""
        
        age = demographics["age"]
        poverty_rate = area_stats.get("poverty_rate", 0)
        
        # Determine insurance type
        if age >= 65:
            insurance_type = "Medicare"
        elif poverty_rate > 20 or random.random() < (poverty_rate / 100):
            insurance_type = random.choice(["Medicaid", "Self-Pay"])
        else:
            insurance_type = "Commercial"
        
        # Copay based on insurance
        if insurance_type == "Self-Pay":
            copay = random.uniform(50, 100)
        elif insurance_type == "Medicaid":
            copay = random.uniform(0, 10)
        elif insurance_type == "Medicare":
            copay = random.uniform(10, 30)
        else:
            copay = random.uniform(15, 40)
        
        return {
            "insurance_type": insurance_type,
            "copay_amount": round(copay, 2),
            "deductible_met": random.choice([True, False]),
            "prior_auth_required": random.choice([True, False]),
            "financial_assistance": poverty_rate > 15 and random.random() < 0.4
        }
    
    def _generate_behavioral_data(
        self,
        risk_level: str,
        area_stats: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate behavioral data"""
        
        if risk_level == "high":
            no_show_rate = random.uniform(25, 45)
            engagement = "low"
            barriers = ["transportation", "cost", "forgetfulness"]
        elif risk_level == "medium":
            no_show_rate = random.uniform(10, 25)
            engagement = "moderate"
            barriers = ["cost", "work_schedule"]
        else:
            no_show_rate = random.uniform(0, 10)
            engagement = "high"
            barriers = []
        
        return {
            "appointment_no_show_rate": round(no_show_rate, 1),
            "portal_engagement": engagement,
            "previous_interventions": random.sample(["phone_calls", "text_reminders", "care_management"], random.randint(0, 2)),
            "response_to_outreach": random.choice(["responsive", "sometimes_responsive", "unresponsive"]),
            "self_reported_barriers": barriers
        }
    
    def _generate_notes(
        self,
        risk_level: str,
        demographics: Dict[str, Any],
        area_stats: Dict[str, Any]
    ) -> str:
        """Generate clinical notes"""
        
        age = demographics["age"]
        zip_code = demographics["zip_code"]
        language = demographics["primary_language"]
        poverty_rate = area_stats.get("poverty_rate", 0)
        
        notes = f"Patient is a {age}-year-old residing in ZIP code {zip_code}. "
        
        if risk_level == "high":
            notes += f"Area demonstrates high socioeconomic challenges (poverty rate: {poverty_rate:.1f}%). "
            notes += "Multiple adherence barriers identified. Requires intensive case management. "
        elif risk_level == "medium":
            notes += "Moderate socioeconomic factors present. Would benefit from targeted support. "
        else:
            notes += "Stable socioeconomic environment. Good prognosis for adherence. "
        
        if language != "English":
            notes += f"Primary language is {language}. Language-appropriate materials recommended. "
        
        return notes
