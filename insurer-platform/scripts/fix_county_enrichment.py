"""
Fix County Enrichment - Fetch county-level data for all ZIP codes
Uses Census Geocoder API instead of FCC for county lookup
"""

import asyncio
import httpx
import os
import sys
from typing import Dict, Any, Optional, List
from datetime import datetime
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
import json

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'backend'))

from models import (
    Base, ZipCodeGeometry, CensusSAHIEData, 
    CensusSAIPEData, CensusCREData, ZipCountyMapping
)
from database import engine, async_session as db_async_session
from config import settings

# Configuration
CENSUS_API_KEY = os.getenv("CENSUS_API_KEY")
if not CENSUS_API_KEY:
    raise RuntimeError("Please set CENSUS_API_KEY environment variable")

SAHIE_YEAR = "2022"
SAIPE_YEAR = "2022"
CRE_YEAR = "2023"

# Batch processing settings
BATCH_SIZE = 50  # Process 50 ZIP codes at a time
CONCURRENT_REQUESTS = 5  # Max concurrent API requests (reduced to avoid rate limiting)
REQUEST_TIMEOUT = 60  # Seconds (increased timeout)


class CountyDataFetcher:
    """Async fetcher for county-level Census data"""
    
    def __init__(self):
        self.client = None
        self.api_key = CENSUS_API_KEY
        self.county_cache = {}  # Cache county lookups by (state_fips, county_fips)
        
    async def __aenter__(self):
        self.client = httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True  # Handle redirects
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()
    
    async def get_county_from_zip_geocoder(self, zip_code: str, centroid_lat: float, centroid_lon: float) -> Optional[Dict[str, str]]:
        """
        Get county FIPS codes from ZIP code using Census Geocoder API
        Uses the centroid lat/lon from the ZIP geometry
        """
        try:
            # Census Geocoder API - returns county for a lat/lon
            url = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
            params = {
                "x": centroid_lon,
                "y": centroid_lat,
                "benchmark": "Public_AR_Current",
                "vintage": "Current_Current",
                "layers": "all",
                "format": "json"
            }
            
            resp = await self.client.get(url, params=params)
            
            if resp.status_code == 200:
                data = resp.json()
                result = data.get("result", {})
                geographies = result.get("geographies", {})
                counties = geographies.get("Counties", [])
                states = geographies.get("States", [])
                
                if counties:
                    county_info = counties[0]
                    state_fips = county_info.get("STATE")
                    county_fips = county_info.get("COUNTY")
                    
                    # Get state name from States geography
                    state_name = ""
                    if states:
                        state_name = states[0].get("NAME", "")
                    
                    if state_fips and county_fips:
                        return {
                            "state_fips": state_fips,
                            "county_fips": county_fips,
                            "state_name": state_name,
                            "county_name": county_info.get("NAME", "")
                        }
        except Exception as e:
            print(f"  ⚠ County lookup failed for {zip_code}: {e}")
        
        return None
    
    async def fetch_sahie_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Fetch SAHIE health insurance data"""
        cache_key = (state_fips, county_fips, "sahie")
        if cache_key in self.county_cache:
            return self.county_cache[cache_key]
        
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
                    
                    result = {
                        "state_fips": state_fips,
                        "county_fips": county_fips,
                        "county_name": raw.get("NAME"),
                        "insured_count": float(raw.get("NIC_PT", 0)),
                        "uninsured_count": float(raw.get("NUI_PT", 0)),
                        "insured_percentage": float(raw.get("PCTIC_PT", 0)),
                        "uninsured_percentage": float(raw.get("PCTUI_PT", 0)),
                        "data_year": SAHIE_YEAR
                    }
                    
                    self.county_cache[cache_key] = result
                    return result
        except Exception as e:
            pass
        
        return None
    
    async def fetch_saipe_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Fetch SAIPE poverty and income data"""
        cache_key = (state_fips, county_fips, "saipe")
        if cache_key in self.county_cache:
            return self.county_cache[cache_key]
        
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
                    
                    result = {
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
                    
                    self.county_cache[cache_key] = result
                    return result
        except Exception:
            pass
        
        return None
    
    async def fetch_cre_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Fetch CRE vulnerability data"""
        cache_key = (state_fips, county_fips, "cre")
        if cache_key in self.county_cache:
            return self.county_cache[cache_key]
        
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
                    
                    result = {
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
                    
                    self.county_cache[cache_key] = result
                    return result
        except Exception:
            pass
        
        return None
    
    async def enrich_zipcode_county_data(self, zip_info: Dict, semaphore: asyncio.Semaphore) -> Dict[str, Any]:
        """Fetch county-level data for a single ZIP code"""
        async with semaphore:
            zip_code = zip_info["zip_code"]
            centroid_lat = zip_info["centroid_lat"]
            centroid_lon = zip_info["centroid_lon"]
            
            result = {
                "zip_code": zip_code,
                "county_info": None,
                "sahie_data": None,
                "saipe_data": None,
                "cre_data": None,
                "errors": []
            }
            
            # Small delay to avoid overwhelming the API
            await asyncio.sleep(0.1)
            
            # Get county mapping using geocoder
            result["county_info"] = await self.get_county_from_zip_geocoder(zip_code, centroid_lat, centroid_lon)
            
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
            
            return result


async def save_batch_to_db(session: AsyncSession, enriched_data: List[Dict[str, Any]]):
    """Save a batch of enriched county data to the database"""
    
    for data in enriched_data:
        zip_code = data["zip_code"]
        
        try:
            # Save county mapping
            if data["county_info"]:
                mapping = ZipCountyMapping(
                    zip_code=zip_code,
                    **data["county_info"]
                )
                session.add(mapping)
            
            # Save SAHIE data (only if not already cached)
            if data["sahie_data"]:
                sahie = CensusSAHIEData(**data["sahie_data"])
                session.add(sahie)
            
            # Save SAIPE data
            if data["saipe_data"]:
                saipe = CensusSAIPEData(**data["saipe_data"])
                session.add(saipe)
            
            # Save CRE data
            if data["cre_data"]:
                cre = CensusCREData(**data["cre_data"])
                session.add(cre)
        
        except Exception as e:
            print(f"  ✗ Error saving {zip_code}: {e}")
    
    await session.commit()


async def main():
    """Main county enrichment process"""
    print("=" * 60)
    print("🏛️  COUNTY-LEVEL CENSUS DATA ENRICHMENT")
    print("=" * 60)
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # Get all ZIP codes with centroids from database
    print("📋 Loading ZIP codes from database...")
    async with db_async_session() as session:
        # Get ZIP code, latitude, longitude from geometry
        result = await session.execute(
            select(
                ZipCodeGeometry.postcode,
                ZipCodeGeometry.lat,
                ZipCodeGeometry.lon
            )
        )
        zip_infos = [
            {
                "zip_code": row[0],
                "centroid_lat": row[1],
                "centroid_lon": row[2]
            }
            for row in result
            if row[1] is not None and row[2] is not None  # Skip ZIPs without centroids
        ]
    
    total_zips = len(zip_infos)
    print(f"✓ Found {total_zips:,} ZIP codes with centroids to enrich\n")
    
    # Process in batches
    fetcher = CountyDataFetcher()
    semaphore = asyncio.Semaphore(CONCURRENT_REQUESTS)
    
    total_processed = 0
    total_success = 0
    total_failed = 0
    
    async with fetcher:
        for i in range(0, total_zips, BATCH_SIZE):
            batch_infos = zip_infos[i:i + BATCH_SIZE]
            batch_num = (i // BATCH_SIZE) + 1
            total_batches = (total_zips + BATCH_SIZE - 1) // BATCH_SIZE
            
            print(f"📦 Batch {batch_num}/{total_batches} - Processing {len(batch_infos)} ZIP codes...")
            
            # Fetch data asynchronously
            tasks = [fetcher.enrich_zipcode_county_data(info, semaphore) for info in batch_infos]
            enriched_batch = await asyncio.gather(*tasks)
            
            # Count successes
            batch_success = sum(1 for data in enriched_batch if data["county_info"] is not None)
            batch_failed = len(batch_infos) - batch_success
            
            # Save to database
            async with db_async_session() as session:
                await save_batch_to_db(session, enriched_batch)
            
            total_processed += len(batch_infos)
            total_success += batch_success
            total_failed += batch_failed
            
            progress_pct = (total_processed / total_zips) * 100
            print(f"✓ Batch complete: {batch_success} success, {batch_failed} failed")
            print(f"📊 Progress: {total_processed:,}/{total_zips:,} ({progress_pct:.1f}%)")
            print(f"💾 County cache size: {len(fetcher.county_cache)} entries\n")
    
    # Summary
    print("=" * 60)
    print("📊 ENRICHMENT SUMMARY")
    print("=" * 60)
    print(f"Total ZIP codes: {total_zips:,}")
    print(f"Successfully enriched: {total_success:,} ({(total_success/total_zips)*100:.1f}%)")
    print(f"Failed: {total_failed:,} ({(total_failed/total_zips)*100:.1f}%)")
    print(f"Unique counties cached: {len(fetcher.county_cache)}")
    print(f"\nCompleted at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("✅ County enrichment complete!")


if __name__ == "__main__":
    asyncio.run(main())
