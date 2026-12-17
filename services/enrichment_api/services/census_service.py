"""
ProGen Healthcare AI - Census Service

Enterprise-grade Census API service implementation.
Provides:
- ACS demographic data
- SAHIE health insurance estimates
- SAIPE income/poverty data
- CRE community resilience
- ZBP business patterns

Features:
- Connection pooling
- Circuit breaker
- Response caching
- Retry with backoff
"""

from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from decimal import Decimal
import asyncio

from .base import RetryableService, AsyncContextManager
from core.config import get_settings
from core.logging import get_logger
from core.exceptions import ExternalServiceError, ValidationError
from infrastructure.cache import cached, get_cache_manager
from infrastructure.http_client import get_http_client
from domain.models import (
    CensusData,
    HealthInsuranceData,
    IncomePovertyData,
    GeoLocation,
)
from domain.enums import DataSource

logger = get_logger(__name__)


class CensusService(RetryableService):
    """
    Enterprise Census API Service.
    
    Fetches demographic, insurance, poverty, and community
    resilience data from multiple Census Bureau APIs.
    
    Features:
    - Automatic retry with exponential backoff
    - Response caching (configurable TTL)
    - Circuit breaker for fault tolerance
    - Connection pooling for performance
    """
    
    # Census API endpoints
    FCC_GEO_URL = "https://geo.fcc.gov/api/census/area"
    ZIPPOPOTAM_URL = "https://api.zippopotam.us/us"
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        acs_year: str = "2022",
        max_retries: int = 3
    ):
        super().__init__(
            service_name="census",
            max_retries=max_retries,
            base_delay=0.5,
            max_delay=10.0
        )
        
        settings = get_settings()
        self._api_key = api_key or settings.census.api_key
        self._acs_year = acs_year or settings.census.acs_year
        self._http_client = get_http_client()
        self._cache = get_cache_manager()
        
        # Census variable definitions
        self._census_variables = {
            "B01003_001E": "total_population",
            "B19013_001E": "median_household_income",
            "B17001_001E": "population_for_poverty_status",
            "B17001_002E": "population_below_poverty",
            "B15003_001E": "population_25_plus_for_education",
            "B15003_022E": "bachelors_degree_or_higher_count",
            "B25003_002E": "owner_occupied_units",
            "B25003_003E": "renter_occupied_units",
            "B08201_002E": "households_no_vehicle",
        }
        
        if not self._api_key:
            self.logger.warning("CENSUS_API_KEY not set. Census features limited.")
    
    @property
    def is_available(self) -> bool:
        """Check if service is available"""
        return bool(self._api_key)
    
    # =========================================================================
    # GEO LOOKUP
    # =========================================================================
    
    @cached(ttl_seconds=86400)  # Cache for 24 hours
    async def get_location_from_zip(
        self,
        zip_code: str
    ) -> Tuple[str, str, str]:
        """
        Get state/county FIPS codes from ZIP code.
        
        Uses Zippopotam for coordinates, then FCC API for FIPS.
        
        Returns:
            Tuple of (state_fips, county_fips, county_name)
        """
        async with AsyncContextManager(self, "get_location_from_zip"):
            # Step 1: Get coordinates from Zippopotam
            coords = await self._get_coordinates(zip_code)
            
            # Step 2: Get FIPS from FCC
            return await self._get_fips_from_coords(
                coords["latitude"],
                coords["longitude"],
                zip_code
            )
    
    async def _get_coordinates(self, zip_code: str) -> Dict[str, str]:
        """Get lat/lon coordinates from ZIP code"""
        url = f"{self.ZIPPOPOTAM_URL}/{zip_code}"
        
        response = await self._http_client.get(url)
        
        if response.status_code != 200:
            raise ValidationError(
                message=f"Invalid ZIP code: {zip_code}",
                field="zip_code",
                value=zip_code
            )
        
        data = response.json()
        places = data.get("places", [])
        
        if not places:
            raise ValidationError(
                message=f"No location data for ZIP: {zip_code}",
                field="zip_code",
                value=zip_code
            )
        
        place = places[0]
        return {
            "latitude": place.get("latitude", ""),
            "longitude": place.get("longitude", ""),
            "city": place.get("place name", ""),
            "state": place.get("state abbreviation", "")
        }
    
    async def _get_fips_from_coords(
        self,
        lat: str,
        lon: str,
        zip_code: str
    ) -> Tuple[str, str, str]:
        """Get FIPS codes from coordinates using FCC API"""
        params = {
            "lat": lat,
            "lon": lon,
            "format": "json"
        }
        
        response = await self._http_client.get(
            self.FCC_GEO_URL,
            params=params
        )
        
        if response.status_code != 200:
            raise ExternalServiceError(
                service_name="FCC API",
                status_code=response.status_code,
                message="Failed to get FIPS codes"
            )
        
        data = response.json()
        results = data.get("results", [])
        
        if not results:
            raise ValidationError(
                message=f"No county data for ZIP: {zip_code}",
                field="zip_code",
                value=zip_code
            )
        
        result = results[0]
        county_fips_full = result.get("county_fips", "")
        
        if not county_fips_full or len(county_fips_full) != 5:
            raise ExternalServiceError(
                service_name="FCC API",
                message=f"Invalid FIPS data for ZIP: {zip_code}"
            )
        
        return (
            county_fips_full[:2],  # state FIPS
            county_fips_full[2:],  # county FIPS
            result.get("county_name", "Unknown")
        )
    
    # =========================================================================
    # ACS DATA
    # =========================================================================
    
    @cached(ttl_seconds=3600)  # Cache for 1 hour
    async def get_acs_data(
        self,
        state_fips: str,
        county_fips: str,
        zip_code: str
    ) -> Optional[CensusData]:
        """
        Fetch American Community Survey (ACS) data.
        
        Provides demographic and socioeconomic indicators.
        """
        async with AsyncContextManager(self, "get_acs_data"):
            variables = ",".join(self._census_variables.keys())
            url = f"https://api.census.gov/data/{self._acs_year}/acs/acs5"
            
            params = {
                "get": f"NAME,{variables}",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "key": self._api_key
            }
            
            try:
                response = await self._http_client.get(url, params=params)
                
                if response.status_code != 200:
                    self.logger.warning(
                        f"ACS API returned {response.status_code}"
                    )
                    return None
                
                data = response.json()
                if len(data) < 2:
                    return None
                
                header, values = data[0], data[1]
                raw = dict(zip(header, values))
                
                return self._parse_acs_response(raw, zip_code)
                
            except Exception as e:
                self.logger.error(f"Error fetching ACS data: {e}")
                return None
    
    def _parse_acs_response(
        self,
        raw: Dict[str, Any],
        zip_code: str
    ) -> CensusData:
        """Parse ACS response into CensusData model"""
        
        def safe_int(val: Any) -> Optional[int]:
            try:
                return int(val) if val and val != "N" else None
            except (ValueError, TypeError):
                return None
        
        def safe_float(val: Any) -> Optional[float]:
            try:
                return float(val) if val and val != "N" else None
            except (ValueError, TypeError):
                return None
        
        total_pop = safe_int(raw.get("B01003_001E"))
        poverty_universe = safe_int(raw.get("B17001_001E"))
        poverty_count = safe_int(raw.get("B17001_002E"))
        
        poverty_rate = None
        if poverty_universe and poverty_count:
            poverty_rate = round((poverty_count / poverty_universe) * 100, 1)
        
        return CensusData(
            zip_code=zip_code,
            total_population=total_pop,
            median_household_income=Decimal(str(safe_int(raw.get("B19013_001E")) or 0)),
            poverty_rate=poverty_rate,
            data_year=int(self._acs_year),
            source=DataSource.CENSUS_ACS
        )
    
    # =========================================================================
    # SAHIE DATA (Health Insurance)
    # =========================================================================
    
    @cached(ttl_seconds=3600)
    async def get_sahie_data(
        self,
        state_fips: str,
        county_fips: str,
        zip_code: str
    ) -> Optional[HealthInsuranceData]:
        """
        Fetch Small Area Health Insurance Estimates (SAHIE).
        
        Provides health insurance coverage rates.
        """
        async with AsyncContextManager(self, "get_sahie_data"):
            url = "https://api.census.gov/data/timeseries/healthins/sahie"
            
            params = {
                "get": "NAME,NIC_PT,NUI_PT,PCTIC_PT,PCTUI_PT",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "time": "2022",
                "AGECAT": "0",
                "SEXCAT": "0",
                "IPRCAT": "0",
                "key": self._api_key
            }
            
            try:
                response = await self._http_client.get(url, params=params)
                
                if response.status_code != 200:
                    return None
                
                data = response.json()
                if len(data) < 2:
                    return None
                
                header, values = data[0], data[1]
                raw = dict(zip(header, values))
                
                return HealthInsuranceData(
                    zip_code=zip_code,
                    state=state_fips,
                    county=raw.get("NAME"),
                    total_uninsured_rate=float(raw.get("PCTUI_PT", 0)),
                    private_coverage_rate=None,
                    public_coverage_rate=None,
                    data_year=2022,
                    source=DataSource.CENSUS_SAHIE
                )
                
            except Exception as e:
                self.logger.error(f"Error fetching SAHIE data: {e}")
                return None
    
    # =========================================================================
    # SAIPE DATA (Income/Poverty)
    # =========================================================================
    
    @cached(ttl_seconds=3600)
    async def get_saipe_data(
        self,
        state_fips: str,
        county_fips: str,
        zip_code: str
    ) -> Optional[IncomePovertyData]:
        """
        Fetch Small Area Income and Poverty Estimates (SAIPE).
        
        Provides accurate county-level poverty and income data.
        """
        async with AsyncContextManager(self, "get_saipe_data"):
            url = "https://api.census.gov/data/timeseries/poverty/saipe"
            
            params = {
                "get": "NAME,SAEPOVALL_PT,SAEPOVRTALL_PT,SAEPOV0_17_PT,SAEMHI_PT",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "YEAR": "2022",
                "key": self._api_key
            }
            
            try:
                response = await self._http_client.get(url, params=params)
                
                if response.status_code != 200:
                    return None
                
                data = response.json()
                if len(data) < 2:
                    return None
                
                header, values = data[0], data[1]
                raw = dict(zip(header, values))
                
                return IncomePovertyData(
                    zip_code=zip_code,
                    state=state_fips,
                    county=raw.get("NAME"),
                    median_household_income=Decimal(str(int(raw.get("SAEMHI_PT", 0)))),
                    poverty_count=int(raw.get("SAEPOVALL_PT", 0)),
                    poverty_rate=float(raw.get("SAEPOVRTALL_PT", 0)),
                    child_poverty_count=int(raw.get("SAEPOV0_17_PT", 0)),
                    data_year=2022,
                    source=DataSource.CENSUS_SAIPE
                )
                
            except Exception as e:
                self.logger.error(f"Error fetching SAIPE data: {e}")
                return None
    
    # =========================================================================
    # CRE DATA (Community Resilience)
    # =========================================================================
    
    @cached(ttl_seconds=3600)
    async def get_cre_data(
        self,
        state_fips: str,
        county_fips: str
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch Community Resilience Estimates (CRE).
        
        Provides social vulnerability scores.
        """
        async with AsyncContextManager(self, "get_cre_data"):
            url = "https://api.census.gov/data/2023/cre"
            
            params = {
                "get": "NAME,POPUNI,PRED0_E,PRED0_PE,PRED12_E,PRED12_PE,PRED3_E,PRED3_PE",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "key": self._api_key
            }
            
            try:
                response = await self._http_client.get(url, params=params)
                
                if response.status_code != 200:
                    return None
                
                data = response.json()
                if len(data) < 2:
                    return None
                
                header, values = data[0], data[1]
                raw = dict(zip(header, values))
                
                # Calculate vulnerability score
                pred0_pct = float(raw.get("PRED0_PE", 0))
                pred12_pct = float(raw.get("PRED12_PE", 0))
                pred3_pct = float(raw.get("PRED3_PE", 0))
                
                vulnerability_score = (
                    pred0_pct * 0.0 + 
                    pred12_pct * 0.5 + 
                    pred3_pct * 1.0
                ) / 100.0
                
                risk_level = "low" if vulnerability_score < 0.3 else (
                    "moderate" if vulnerability_score < 0.6 else "high"
                )
                
                return {
                    "county_name": raw.get("NAME"),
                    "population": int(raw.get("POPUNI", 0)),
                    "vulnerability_score": round(vulnerability_score, 3),
                    "risk_level": risk_level,
                    "year": "2023"
                }
                
            except Exception as e:
                self.logger.error(f"Error fetching CRE data: {e}")
                return None
    
    # =========================================================================
    # ZBP DATA (Business Patterns)
    # =========================================================================
    
    @cached(ttl_seconds=3600)
    async def get_zbp_data(
        self,
        zip_code: str
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch ZIP Code Business Patterns (ZBP).
        
        Provides healthcare facility counts.
        """
        async with AsyncContextManager(self, "get_zbp_data"):
            url = "https://api.census.gov/data/2023/cbp"
            
            naics_codes = {
                "621": "ambulatory_health_services",
                "622": "hospitals",
                "446110": "pharmacies",
                "4451": "grocery_stores"
            }
            
            facilities = {}
            
            for naics_code, facility_type in naics_codes.items():
                params = {
                    "get": "NAME,ESTAB,EMP",
                    "for": f"zipcode:{zip_code}",
                    "NAICS2017": naics_code,
                    "key": self._api_key
                }
                
                try:
                    response = await self._http_client.get(url, params=params)
                    
                    if response.status_code == 200:
                        data = response.json()
                        if len(data) >= 2:
                            header, values = data[0], data[1]
                            raw = dict(zip(header, values))
                            
                            estab = raw.get("ESTAB")
                            facilities[facility_type] = {
                                "establishments": int(estab) if estab and estab != "N" else 0
                            }
                    else:
                        facilities[facility_type] = {"establishments": 0}
                        
                except Exception:
                    facilities[facility_type] = {"establishments": 0}
            
            return facilities
    
    # =========================================================================
    # HEALTH CHECK
    # =========================================================================
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Census service health"""
        base_health = await super().health_check()
        
        # Test API connectivity
        api_healthy = False
        if self._api_key:
            try:
                url = f"https://api.census.gov/data/{self._acs_year}/acs/acs5"
                params = {
                    "get": "NAME",
                    "for": "state:01",
                    "key": self._api_key
                }
                response = await self._http_client.get(url, params=params)
                api_healthy = response.status_code == 200
            except Exception:
                api_healthy = False
        
        return {
            **base_health,
            "api_key_configured": bool(self._api_key),
            "api_healthy": api_healthy,
            "acs_year": self._acs_year
        }
