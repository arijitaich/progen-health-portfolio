"""
Batch Enrichment Script - Pre-fetch Census data for all US ZIP codes
Fetches data from multiple Census API endpoints asynchronously and stores in database
"""

import asyncio
import httpx
import os
import sys
from typing import Dict, Any, Optional, List
from datetime import datetime
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import sessionmaker

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'backend'))

from models import (
    Base, ZipCodeGeometry, CensusACSData, CensusSAHIEData, 
    CensusSAIPEData, CensusCREData, ZBPData, ZipCountyMapping
)
from database import engine, async_session as db_async_session
from config import settings

# Configuration
CENSUS_API_KEY = os.getenv("CENSUS_API_KEY")
if not CENSUS_API_KEY:
    raise RuntimeError("Please set CENSUS_API_KEY environment variable")

ACS_YEAR = "2022"
ACS_SURVEY = "acs5"
SAHIE_YEAR = "2022"
SAIPE_YEAR = "2022"
CRE_YEAR = "2023"
ZBP_YEAR = "2023"

# Batch processing settings
BATCH_SIZE = 100  # Process 100 ZIP codes at a time
CONCURRENT_REQUESTS = 10  # Max concurrent API requests
REQUEST_TIMEOUT = 30  # Seconds


class CensusDataFetcher:
    """Async fetcher for Census data"""
    
    def __init__(self):
        self.client = None
        self.api_key = CENSUS_API_KEY
        
        # Census variable definitions for ACS
        self.census_variables = {
            "B01003_001E": "total_population",
            "B19013_001E": "median_household_income",
            "B17001_001E": "population_for_poverty_status",
            "B17001_002E": "population_below_poverty",
            "B15003_001E": "population_25_plus_for_education",
            "B15003_022E": "bachelors_degree_or_higher_count",
            "B25003_002E": "owner_occupied_units",
            "B25003_003E": "renter_occupied_units",
            "B25070_001E": "renter_households_total",
            "B25070_010E": "renter_households_rent_over_35pct",
            "B08201_002E": "households_no_vehicle",
            "B02001_002E": "white_alone_count",
            "B02001_003E": "black_alone_count",
            "B03003_003E": "hispanic_latino_origin_count",
        }
    
    async def __aenter__(self):
        self.client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()
    
    async def fetch_acs_data(self, zip_code: str) -> Optional[Dict[str, Any]]:
        """Fetch ACS 5-Year data for a ZIP code"""
        try:
            var_list = ",".join(["NAME"] + list(self.census_variables.keys()))
            base_url = f"https://api.census.gov/data/{ACS_YEAR}/acs/{ACS_SURVEY}"
            url = f"{base_url}?get={var_list}&for=zip code tabulation area:{zip_code}&key={self.api_key}"
            
            resp = await self.client.get(url)
            
            if resp.status_code == 200:
                arr = resp.json()
                if len(arr) >= 2:
                    header, values = arr[0], arr[1]
                    raw = dict(zip(header, values))
                    
                    # Parse and convert values
                    result = {"zip_code": zip_code}
                    SENTINEL_VALUES = {-666666666, -999999999, -888888888, -222222222}
                    
                    for var_code, friendly in self.census_variables.items():
                        val = raw.get(var_code)
                        if val is None or val == "":
                            result[friendly] = None
                        else:
                            try:
                                num_val = int(val)
                                result[friendly] = None if num_val in SENTINEL_VALUES else num_val
                            except ValueError:
                                try:
                                    result[friendly] = float(val)
                                except ValueError:
                                    result[friendly] = None
                    
                    # Calculate derived metrics
                    pop_for_pov = result.get("population_for_poverty_status") or 0
                    below_pov = result.get("population_below_poverty") or 0
                    if pop_for_pov > 0 and below_pov is not None:
                        result["poverty_rate_pct"] = round(100 * below_pov / pop_for_pov, 2)
                    
                    own = result.get("owner_occupied_units") or 0
                    rent = result.get("renter_occupied_units") or 0
                    total_hh = own + rent
                    if total_hh > 0:
                        result["pct_owner_occupied"] = round(100 * own / total_hh, 2)
                        result["pct_renter_occupied"] = round(100 * rent / total_hh, 2)
                    
                    rent_tot = result.get("renter_households_total")
                    rent_burdened = result.get("renter_households_rent_over_35pct")
                    if rent_tot and rent_burdened is not None and rent_tot > 0:
                        result["pct_rent_burdened_renters"] = round(100 * rent_burdened / rent_tot, 2)
                    
                    pop_25_plus = result.get("population_25_plus_for_education")
                    bachelors_plus = result.get("bachelors_degree_or_higher_count")
                    if pop_25_plus and bachelors_plus is not None and pop_25_plus > 0:
                        result["pct_bachelors_or_higher"] = round(100 * bachelors_plus / pop_25_plus, 2)
                    
                    result["data_source"] = f"ACS {ACS_SURVEY.upper()} {ACS_YEAR}"
                    result["data_year"] = ACS_YEAR
                    
                    return result
        except Exception as e:
            print(f"  ✗ ACS data fetch failed for {zip_code}: {e}")
        
        return None
    
    async def get_county_from_zip(self, zip_code: str) -> Optional[Dict[str, str]]:
        """Get county FIPS codes from ZIP code using FCC API"""
        try:
            url = f"https://geo.fcc.gov/api/census/area?lat=&lon=&format=json&censusYear=2020&showall=false&zip={zip_code}"
            resp = await self.client.get(url)
            
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results", [])
                if results:
                    first = results[0]
                    return {
                        "state_fips": first.get("state_fips"),
                        "county_fips": first.get("county_fips"),
                        "state_name": first.get("state_name"),
                        "county_name": first.get("county_name")
                    }
        except Exception as e:
            print(f"  ✗ County lookup failed for {zip_code}: {e}")
        
        return None
    
    async def fetch_sahie_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Fetch SAHIE health insurance data"""
        try:
            sahie_url = "https://api.census.gov/data/timeseries/healthins/sahie"
            params = {
                "get": "NAME,NIC_PT,NUI_PT,PCTIC_PT,PCTUI_PT",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "YEAR": SAHIE_YEAR,
                "AGECAT": "0",
                "IPRCAT": "0",
                "key": self.api_key
            }
            
            resp = await self.client.get(sahie_url, params=params)
            
            if resp.status_code == 200:
                arr = resp.json()
                if len(arr) >= 2:
                    header, values = arr[0], arr[1]
                    raw = dict(zip(header, values))
                    
                    return {
                        "state_fips": state_fips,
                        "county_fips": county_fips,
                        "county_name": raw.get("NAME"),
                        "insured_count": float(raw.get("NIC_PT", 0)),
                        "uninsured_count": float(raw.get("NUI_PT", 0)),
                        "insured_percentage": float(raw.get("PCTIC_PT", 0)),
                        "uninsured_percentage": float(raw.get("PCTUI_PT", 0)),
                        "data_year": SAHIE_YEAR
                    }
        except Exception:
            pass
        
        return None
    
    async def fetch_saipe_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Fetch SAIPE poverty and income data"""
        try:
            saipe_url = "https://api.census.gov/data/timeseries/poverty/saipe"
            params = {
                "get": "NAME,SAEPOVALL_PT,SAEPOVRTALL_PT,SAEPOV0_17_PT,SAEPOV5_17R_PT,SAEMHI_PT,SAEPOVU_ALL",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "YEAR": SAIPE_YEAR,
                "key": self.api_key
            }
            
            resp = await self.client.get(saipe_url, params=params)
            
            if resp.status_code == 200:
                arr = resp.json()
                if len(arr) >= 2:
                    header, values = arr[0], arr[1]
                    raw = dict(zip(header, values))
                    
                    return {
                        "state_fips": state_fips,
                        "county_fips": county_fips,
                        "county_name": raw.get("NAME"),
                        "total_poverty_count": int(raw.get("SAEPOVALL_PT", 0)),
                        "poverty_rate_pct": float(raw.get("SAEPOVRTALL_PT", 0)),
                        "children_under_18_poverty_count": int(raw.get("SAEPOV0_17_PT", 0)),
                        "children_5_17_poverty_count": int(raw.get("SAEPOV5_17R_PT", 0)),
                        "median_household_income": int(raw.get("SAEMHI_PT", 0)),
                        "poverty_universe_count": int(raw.get("SAEPOVU_ALL", 0)),
                        "data_year": SAIPE_YEAR
                    }
        except Exception:
            pass
        
        return None
    
    async def fetch_cre_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Fetch CRE vulnerability data"""
        try:
            cre_url = "https://api.census.gov/data/2023/cre"
            params = {
                "get": "NAME,POPUNI,PRED0_E,PRED0_PE,PRED12_E,PRED12_PE,PRED3_E,PRED3_PE",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "key": self.api_key
            }
            
            resp = await self.client.get(cre_url, params=params)
            
            if resp.status_code == 200:
                arr = resp.json()
                if len(arr) >= 2:
                    header, values = arr[0], arr[1]
                    raw = dict(zip(header, values))
                    
                    pred0_pct = float(raw.get("PRED0_PE", 0))
                    pred12_pct = float(raw.get("PRED12_PE", 0))
                    pred3_pct = float(raw.get("PRED3_PE", 0))
                    
                    vulnerability_score = (pred0_pct * 0.0 + pred12_pct * 0.5 + pred3_pct * 1.0) / 100.0
                    
                    if vulnerability_score < 0.3:
                        risk_level = "low"
                    elif vulnerability_score < 0.6:
                        risk_level = "moderate"
                    else:
                        risk_level = "high"
                    
                    return {
                        "state_fips": state_fips,
                        "county_fips": county_fips,
                        "county_name": raw.get("NAME"),
                        "population": int(raw.get("POPUNI", 0)),
                        "zero_components_count": int(raw.get("PRED0_E", 0)),
                        "zero_components_pct": pred0_pct,
                        "one_two_components_count": int(raw.get("PRED12_E", 0)),
                        "one_two_components_pct": pred12_pct,
                        "three_plus_components_count": int(raw.get("PRED3_E", 0)),
                        "three_plus_components_pct": pred3_pct,
                        "vulnerability_score": round(vulnerability_score, 3),
                        "risk_level": risk_level,
                        "data_year": CRE_YEAR
                    }
        except Exception:
            pass
        
        return None
    
    async def fetch_zbp_data(self, zip_code: str) -> Optional[Dict[str, Any]]:
        """Fetch ZBP healthcare facilities data"""
        try:
            zbp_url = f"https://api.census.gov/data/{ZBP_YEAR}/cbp"
            
            naics_codes = {
                "621": "ambulatory_health",
                "622": "hospital",
                "446110": "pharmacy",
                "4451": "grocery"
            }
            
            result = {
                "zip_code": zip_code,
                "data_year": ZBP_YEAR
            }
            
            for naics_code, facility_type in naics_codes.items():
                params = {
                    "get": "NAME,ESTAB,EMP",
                    "for": f"zipcode:{zip_code}",
                    "NAICS2017": naics_code,
                    "key": self.api_key
                }
                
                resp = await self.client.get(zbp_url, params=params)
                
                if resp.status_code == 200:
                    try:
                        arr = resp.json()
                        if len(arr) >= 2:
                            header, values = arr[0], arr[1]
                            raw = dict(zip(header, values))
                            
                            estab = raw.get("ESTAB")
                            emp = raw.get("EMP")
                            
                            result[f"{facility_type}_establishments"] = int(estab) if estab and estab != "N" else 0
                            result[f"{facility_type}_employees"] = int(emp) if emp and emp != "N" else 0
                    except (ValueError, KeyError, IndexError):
                        result[f"{facility_type}_establishments"] = 0
                        result[f"{facility_type}_employees"] = 0
            
            # Calculate access levels
            total_healthcare = (result.get("ambulatory_health_establishments", 0) + 
                              result.get("hospital_establishments", 0))
            total_pharmacies = result.get("pharmacy_establishments", 0)
            total_grocery = result.get("grocery_establishments", 0)
            
            if total_healthcare >= 5:
                result["healthcare_access"] = "high"
            elif total_healthcare >= 2:
                result["healthcare_access"] = "moderate"
            else:
                result["healthcare_access"] = "limited"
            
            if total_pharmacies >= 3:
                result["pharmacy_access"] = "high"
            elif total_pharmacies >= 1:
                result["pharmacy_access"] = "moderate"
            else:
                result["pharmacy_access"] = "limited"
            
            if total_grocery >= 2:
                result["food_access"] = "adequate"
            elif total_grocery >= 1:
                result["food_access"] = "limited"
            else:
                result["food_access"] = "food_desert"
            
            return result
        except Exception:
            pass
        
        return None
    
    async def enrich_zipcode(self, zip_code: str, semaphore: asyncio.Semaphore) -> Dict[str, Any]:
        """Fetch all data for a single ZIP code"""
        async with semaphore:
            result = {
                "zip_code": zip_code,
                "acs_data": None,
                "county_info": None,
                "sahie_data": None,
                "saipe_data": None,
                "cre_data": None,
                "zbp_data": None,
                "errors": []
            }
            
            # Fetch ACS data (ZIP level)
            result["acs_data"] = await self.fetch_acs_data(zip_code)
            if not result["acs_data"]:
                result["errors"].append("ACS data not available")
            
            # Get county mapping
            result["county_info"] = await self.get_county_from_zip(zip_code)
            
            if result["county_info"]:
                state_fips = result["county_info"]["state_fips"]
                county_fips = result["county_info"]["county_fips"]
                
                # Fetch county-level data in parallel
                sahie_task = self.fetch_sahie_data(state_fips, county_fips)
                saipe_task = self.fetch_saipe_data(state_fips, county_fips)
                cre_task = self.fetch_cre_data(state_fips, county_fips)
                
                result["sahie_data"], result["saipe_data"], result["cre_data"] = await asyncio.gather(
                    sahie_task, saipe_task, cre_task
                )
            else:
                result["errors"].append("County mapping not available")
            
            # Fetch ZBP data (ZIP level)
            result["zbp_data"] = await self.fetch_zbp_data(zip_code)
            
            return result


async def save_batch_to_db(session: AsyncSession, enriched_data: List[Dict[str, Any]]):
    """Save a batch of enriched data to the database"""
    
    for data in enriched_data:
        zip_code = data["zip_code"]
        
        try:
            # Save ACS data
            if data["acs_data"]:
                acs = CensusACSData(**data["acs_data"])
                await session.merge(acs)
            
            # Save county mapping
            if data["county_info"]:
                mapping = ZipCountyMapping(
                    zip_code=zip_code,
                    **data["county_info"]
                )
                await session.merge(mapping)
            
            # Save SAHIE data
            if data["sahie_data"]:
                sahie = CensusSAHIEData(**data["sahie_data"])
                await session.merge(sahie)
            
            # Save SAIPE data
            if data["saipe_data"]:
                saipe = CensusSAIPEData(**data["saipe_data"])
                await session.merge(saipe)
            
            # Save CRE data
            if data["cre_data"]:
                cre = CensusCREData(**data["cre_data"])
                await session.merge(cre)
            
            # Save ZBP data
            if data["zbp_data"]:
                zbp = ZBPData(**data["zbp_data"])
                await session.merge(zbp)
        
        except Exception as e:
            print(f"  ✗ Error saving {zip_code}: {e}")
    
    await session.commit()


async def main():
    """Main enrichment process"""
    print("=" * 60)
    print("🌍 US ZIP CODE CENSUS DATA ENRICHMENT")
    print("=" * 60)
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # Create tables if they don't exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Get all ZIP codes from database
    print("📋 Loading ZIP codes from database...")
    async with db_async_session() as session:
        result = await session.execute(select(ZipCodeGeometry.postcode))
        zip_codes = [row[0] for row in result]
    
    total_zips = len(zip_codes)
    print(f"✓ Found {total_zips:,} ZIP codes to enrich\n")
    
    # Process in batches
    fetcher = CensusDataFetcher()
    semaphore = asyncio.Semaphore(CONCURRENT_REQUESTS)
    
    total_processed = 0
    total_success = 0
    total_failed = 0
    
    async with fetcher:
        for i in range(0, total_zips, BATCH_SIZE):
            batch_zips = zip_codes[i:i + BATCH_SIZE]
            batch_num = (i // BATCH_SIZE) + 1
            total_batches = (total_zips + BATCH_SIZE - 1) // BATCH_SIZE
            
            print(f"📦 Batch {batch_num}/{total_batches} - Processing {len(batch_zips)} ZIP codes...")
            
            # Fetch data asynchronously
            tasks = [fetcher.enrich_zipcode(zip_code, semaphore) for zip_code in batch_zips]
            enriched_batch = await asyncio.gather(*tasks)
            
            # Count successes
            batch_success = sum(1 for data in enriched_batch if data["acs_data"] is not None)
            batch_failed = len(batch_zips) - batch_success
            
            # Save to database
            async with db_async_session() as session:
                await save_batch_to_db(session, enriched_batch)
            
            total_processed += len(batch_zips)
            total_success += batch_success
            total_failed += batch_failed
            
            progress_pct = (total_processed / total_zips) * 100
            print(f"✓ Batch complete: {batch_success} success, {batch_failed} failed")
            print(f"📊 Progress: {total_processed:,}/{total_zips:,} ({progress_pct:.1f}%)\n")
    
    # Summary
    print("=" * 60)
    print("📊 ENRICHMENT SUMMARY")
    print("=" * 60)
    print(f"Total ZIP codes: {total_zips:,}")
    print(f"Successfully enriched: {total_success:,} ({(total_success/total_zips)*100:.1f}%)")
    print(f"Failed: {total_failed:,} ({(total_failed/total_zips)*100:.1f}%)")
    print(f"\nCompleted at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("✅ Enrichment complete!")


if __name__ == "__main__":
    asyncio.run(main())
