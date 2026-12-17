"""
Fix County Enrichment - Using HUD ZIP-County Crosswalk
Downloads the HUD USPS Crosswalk file and uses it to map ZIPs to counties
Then fetches county-level Census data
"""

import asyncio
import httpx
import os
import sys
import csv
import io
from typing import Dict, Any, Optional, List
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'backend'))

from models import (
    Base, ZipCodeGeometry, CensusSAHIEData, 
    CensusSAIPEData, CensusCREData, ZipCountyMapping
)
from database import engine, async_session as db_async_session
from sqlalchemy import and_

# Configuration
CENSUS_API_KEY = os.getenv("CENSUS_API_KEY")
if not CENSUS_API_KEY:
    raise RuntimeError("Please set CENSUS_API_KEY environment variable")

SAHIE_YEAR = "2022"
SAIPE_YEAR = "2022"
CRE_YEAR = "2023"

# HUD USPS Crosswalk file
HUD_CROSSWALK_URL = "https://www.huduser.gov/hudapi/public/usps?type=4&query=All"

# Batch processing settings
BATCH_SIZE = 100  # Process 100 ZIP codes at a time
CONCURRENT_REQUESTS = 10  # Max concurrent API requests
REQUEST_TIMEOUT = 30  # Seconds


async def download_zip_county_crosswalk() -> Dict[str, Dict[str, str]]:
    """
    Download HUD USPS ZIP-County crosswalk
    Returns: {zip_code: {"state_fips": "06", "county_fips": "037", "state_name": "CA", "county_name": "Los Angeles"}}
    """
    print("📥 Downloading HUD USPS ZIP-County Crosswalk...")
    
    # State FIPS to name mapping (abbreviated)
    STATE_NAMES = {
        "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
        "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
        "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
        "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
        "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
        "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
        "54": "WV", "55": "WI", "56": "WY", "60": "AS", "66": "GU", "69": "MP", "72": "PR", "78": "VI"
    }
    
    try:
        # Try alternative: Use Census Gazetteer file
        # This is a public file that maps ZIPs to counties
        url = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt"
        
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.get(url)
            
            if resp.status_code == 200:
                print("✓ Downloaded Census ZCTA-County relationship file")
                
                # Parse the pipe-delimited file
                crosswalk = {}
                reader = csv.DictReader(io.StringIO(resp.text), delimiter='|')
                
                for row in reader:
                    zip_code = row.get('GEOID_ZCTA5_20', '').strip()
                    state_county = row.get('GEOID_COUNTY_20', '').strip()
                    county_name = row.get('NAMELSAD_COUNTY_20', '').strip()
                    
                    # Extract state and county FIPS from GEOID (format: SSCCC where SS=state, CCC=county)
                    if zip_code and state_county and len(state_county) == 5:
                        state_fips = state_county[:2]
                        county_fips = state_county[2:]
                        state_name = STATE_NAMES.get(state_fips, state_fips)
                        
                        # Use first mapping found (most ZIPs are in one county)
                        if zip_code not in crosswalk:
                            crosswalk[zip_code] = {
                                "state_fips": state_fips,
                                "county_fips": county_fips,
                                "state_name": state_name,
                                "county_name": county_name
                            }
                
                print(f"✓ Loaded {len(crosswalk):,} ZIP-to-County mappings")
                return crosswalk
    
    except Exception as e:
        print(f"✗ Error downloading crosswalk: {e}")
    
    return {}


class CountyDataFetcher:
    """Async fetcher for county-level Census data"""
    
    def __init__(self):
        self.client = None
        self.api_key = CENSUS_API_KEY
        self.county_cache = {}  # Cache county lookups by (state_fips, county_fips)
        
    async def __aenter__(self):
        self.client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()
    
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
        except Exception:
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
    
    async def enrich_zipcode_county_data(self, zip_code: str, county_info: Dict[str, str], semaphore: asyncio.Semaphore) -> Dict[str, Any]:
        """Fetch county-level data for a single ZIP code"""
        async with semaphore:
            result = {
                "zip_code": zip_code,
                "county_info": county_info,
                "sahie_data": None,
                "saipe_data": None,
                "cre_data": None,
                "errors": []
            }
            
            if county_info:
                state_fips = county_info["state_fips"]
                county_fips = county_info["county_fips"]
                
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


async def save_batch_to_db(session: AsyncSession, enriched_data: List[Dict[str, Any]], processed_counties: set):
    """Save a batch of enriched county data to the database (idempotent)"""
    
    for data in enriched_data:
        zip_code = data["zip_code"]
        
        try:
            # Save county mapping (always insert, it's unique per ZIP)
            if data["county_info"]:
                mapping = ZipCountyMapping(
                    zip_code=zip_code,
                    **data["county_info"]
                )
                session.add(mapping)
            
            # Only insert county-level data once per unique county
            if data["county_info"]:
                county_key = (data["county_info"]["state_fips"], data["county_info"]["county_fips"])
                
                if county_key not in processed_counties:
                    # Save SAHIE data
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
                    
                    # Mark this county as processed
                    processed_counties.add(county_key)
        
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
    
    # Download ZIP-County crosswalk
    zip_county_map = await download_zip_county_crosswalk()
    
    if not zip_county_map:
        print("✗ Failed to download ZIP-County crosswalk. Exiting.")
        return
    
    # Get all ZIP codes from database
    print("\n📋 Loading ZIP codes from database...")
    async with db_async_session() as session:
        result = await session.execute(select(ZipCodeGeometry.postcode))
        zip_codes = [row[0] for row in result]
        
        # Get ZIPs that already have county mappings
        existing_result = await session.execute(select(ZipCountyMapping.zip_code))
        existing_mappings = set(row[0] for row in existing_result)
    
    # Filter to only ZIPs that have county mappings in crosswalk but NOT in database
    zip_codes_with_counties = [
        z for z in zip_codes if z in zip_county_map and z not in existing_mappings
    ]
    
    total_zips = len(zip_codes_with_counties)
    skipped = len(existing_mappings)
    print(f"✓ Found {total_zips:,} ZIP codes needing county mappings")
    print(f"⏭️  Skipped {skipped:,} ZIPs that already have mappings\n")
    
    # Process in batches
    fetcher = CountyDataFetcher()
    semaphore = asyncio.Semaphore(CONCURRENT_REQUESTS)
    processed_counties = set()  # Track counties we've already inserted
    
    total_processed = 0
    total_success = 0
    total_failed = 0
    
    async with fetcher:
        for i in range(0, total_zips, BATCH_SIZE):
            batch_zips = zip_codes_with_counties[i:i + BATCH_SIZE]
            batch_num = (i // BATCH_SIZE) + 1
            total_batches = (total_zips + BATCH_SIZE - 1) // BATCH_SIZE
            
            print(f"📦 Batch {batch_num}/{total_batches} - Processing {len(batch_zips)} ZIP codes...")
            
            # Fetch data asynchronously
            tasks = [
                fetcher.enrich_zipcode_county_data(z, zip_county_map.get(z), semaphore)
                for z in batch_zips
            ]
            enriched_batch = await asyncio.gather(*tasks)
            
            # Count successes
            batch_success = sum(1 for data in enriched_batch if data["county_info"] is not None)
            batch_failed = len(batch_zips) - batch_success
            
            # Save to database
            async with db_async_session() as session:
                await save_batch_to_db(session, enriched_batch, processed_counties)
            
            total_processed += len(batch_zips)
            total_success += batch_success
            total_failed += batch_failed
            
            progress_pct = (total_processed / total_zips) * 100
            print(f"✓ Batch complete: {batch_success} success, {batch_failed} failed")
            print(f"📊 Progress: {total_processed:,}/{total_zips:,} ({progress_pct:.1f}%)")
            print(f"💾 County cache size: {len(fetcher.county_cache)} unique counties\n")
    
    # Summary
    print("=" * 60)
    print("📊 ENRICHMENT SUMMARY")
    print("=" * 60)
    print(f"Total ZIP codes: {total_zips:,}")
    print(f"Successfully enriched: {total_success:,} ({(total_success/total_zips)*100:.1f}%)")
    print(f"Failed: {total_failed:,} ({(total_failed/total_zips)*100:.1f}%)")
    print(f"Unique counties processed: {len(fetcher.county_cache)}")
    print(f"\nCompleted at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("✅ County enrichment complete!")


if __name__ == "__main__":
    asyncio.run(main())
