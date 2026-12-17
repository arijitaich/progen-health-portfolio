"""
ProGen Health - Outbreak Data Integration Service
Aggregates disease outbreak data from multiple open sources:
- CDC NNDSS (National Notifiable Diseases Surveillance System)
- CDC FluView (Influenza Surveillance) via Delphi Epidata
- Delphi COVIDcast (COVID-19 data 2020-2023)
- Project Tycho (Historical Disease Data)
- HealthMap/ProMED (Real-time outbreak alerts)
- Gemini 2.5 Flash with Web Search (fills historical gaps)

Maps data to ZIP code level using county-to-ZIP crosswalk.
"""

import asyncio
import aiohttp
import sqlite3
import json
import os
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from collections import defaultdict
import xml.etree.ElementTree as ET

# Database path for ZIP-to-County mapping
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CENSUS_DB_PATH = os.path.join(BASE_DIR, "insurer-platform", "progen_adherence.db")

# Gemini API Key (set via environment variable or config)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")


@dataclass
class OutbreakRecord:
    """Represents a single outbreak/disease occurrence record"""
    disease: str
    location_type: str  # 'zip', 'county', 'state', 'city'
    location_code: str  # ZIP, FIPS, state code, or city name
    location_name: str
    state: str
    year: int
    month: Optional[int]
    week: Optional[int]
    case_count: int
    death_count: Optional[int]
    source: str
    source_url: Optional[str]
    confidence: str  # 'high', 'medium', 'low' - based on data quality
    raw_data: Optional[Dict] = None


class OutbreakDataService:
    """
    Integrates multiple disease outbreak data sources and provides
    ZIP-code level outbreak history.
    """
    
    # CDC FluView API endpoints (legacy - unreliable)
    FLUVIEW_API = "https://gis.cdc.gov/grasp/fluview/fluportaldashboard.json"
    
    # CMU Delphi Epidata API - Reliable alternative for FluView and COVID data
    # https://cmu-delphi.github.io/delphi-epidata/
    DELPHI_API = "https://api.delphi.cmu.edu/epidata"
    
    # Project Tycho API (historical data 1888-2018)
    TYCHO_API = "https://www.tycho.pitt.edu/api/query"
    TYCHO_API_KEY = os.environ.get("TYCHO_API_KEY", "")
    
    # ProMED RSS for real-time alerts
    PROMED_RSS = "https://promedmail.org/promed-posts/feed/"
    
    # Gemini API for web search to fill historical gaps
    GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    
    # Common notifiable diseases to track
    TRACKED_DISEASES = [
        "Influenza", "COVID-19", "Measles", "Mumps", "Pertussis",
        "Hepatitis A", "Hepatitis B", "Hepatitis C", "Salmonellosis",
        "E. coli", "Tuberculosis", "Meningitis", "Legionellosis",
        "Lyme Disease", "West Nile Virus", "Zika", "Dengue",
        "Chickenpox", "Shigellosis", "Campylobacter"
    ]
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self.zip_county_cache: Dict[str, Dict] = {}
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=60),
            headers={"User-Agent": "ProGenHealth-OutbreakService/1.0"}
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
            
    def get_county_for_zip(self, zip_code: str) -> Optional[Dict]:
        """Get county information for a ZIP code from local database"""
        if zip_code in self.zip_county_cache:
            return self.zip_county_cache[zip_code]
            
        try:
            conn = sqlite3.connect(CENSUS_DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT zip_code, county_fips, county_name, state_fips, state_name
                FROM zip_county_mapping
                WHERE zip_code = ?
            """, (zip_code,))
            
            row = cursor.fetchone()
            conn.close()
            
            if row:
                result = {
                    "zip_code": row[0],
                    "county_fips": row[1],
                    "county_name": row[2],
                    "state_fips": row[3],
                    "state_name": row[4]
                }
                self.zip_county_cache[zip_code] = result
                return result
                
        except Exception as e:
            print(f"[OutbreakService] Error getting county for ZIP {zip_code}: {e}")
            
        return None
    
    async def fetch_cdc_fluview_data(self, state: str = None, years: List[int] = None) -> List[OutbreakRecord]:
        """
        Fetch influenza surveillance data from CMU Delphi Epidata API (FluView)
        This is more reliable than the CDC's direct FluView API
        Data: Weekly ILI (Influenza-Like Illness) from ILINet
        Coverage: 1997-present
        """
        records = []
        
        if years is None:
            current_year = datetime.now().year
            years = list(range(current_year - 5, current_year + 1))
        
        try:
            # Convert state name to lowercase abbreviation for Delphi API
            state_abbrev = self.normalize_state(state).lower() if state else "nat"
            
            # Build epiweek ranges (YYYYWW format)
            # Each year has 52-53 weeks
            for year in years:
                start_week = f"{year}01"
                end_week = f"{year}52"
                
                url = f"{self.DELPHI_API}/fluview/"
                params = {
                    "regions": state_abbrev,
                    "epiweeks": f"{start_week}-{end_week}"
                }
                
                async with self.session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        if data.get("result") == 1 and data.get("epidata"):
                            for item in data["epidata"]:
                                try:
                                    epiweek = item.get("epiweek", 0)
                                    record_year = int(str(epiweek)[:4])
                                    week_num = int(str(epiweek)[4:])
                                    month = min(12, max(1, (week_num - 1) // 4 + 1))
                                    
                                    # num_ili is actual ILI patient count
                                    ili_count = int(item.get("num_ili", 0))
                                    
                                    if ili_count > 0:
                                        record = OutbreakRecord(
                                            disease="Influenza (ILI)",
                                            location_type="state",
                                            location_code=state_abbrev.upper(),
                                            location_name=self.STATE_ABBREV_REVERSE.get(state_abbrev.upper(), state_abbrev),
                                            state=self.STATE_ABBREV_REVERSE.get(state_abbrev.upper(), state_abbrev),
                                            year=record_year,
                                            month=month,
                                            week=week_num,
                                            case_count=ili_count,
                                            death_count=None,
                                            source="Delphi FluView",
                                            source_url="https://cmu-delphi.github.io/delphi-epidata/",
                                            confidence="high",
                                            raw_data={
                                                "wili": item.get("wili"),  # Weighted ILI %
                                                "ili": item.get("ili"),    # ILI %
                                                "num_patients": item.get("num_patients")
                                            }
                                        )
                                        records.append(record)
                                except (ValueError, TypeError):
                                    continue
                        
                # Small delay between year queries
                await asyncio.sleep(0.2)
                            
        except Exception as e:
            print(f"[OutbreakService] Delphi FluView fetch error: {e}")
            
        return records
    
    async def fetch_delphi_covid_data(self, state: str = None, 
                                       start_year: int = 2020, 
                                       end_year: int = None) -> List[OutbreakRecord]:
        """
        Fetch COVID-19 data from CMU Delphi Epidata COVIDcast API
        Data sources: JHU CSSE, HHS hospitalizations, safegraph, etc.
        Coverage: 2020-03 to 2023 (JHU CSSE data)
        
        This fills the gap between Tycho (ends 2018) and NNDSS (starts 2022)
        """
        records = []
        
        if end_year is None:
            end_year = 2023  # JHU data collection ended March 2023
            
        # COVID-19 data starts March 2020
        start_year = max(start_year, 2020)
        end_year = min(end_year, 2023)
        
        if start_year > 2023:
            print(f"[OutbreakService]   COVIDcast: No data after 2023")
            return records
        
        try:
            # Convert state name to lowercase abbreviation
            state_abbrev = self.normalize_state(state).lower() if state else None
            
            # Fetch by year to get manageable chunks
            for year in range(start_year, end_year + 1):
                # Build date range for each year (YYYYMMDD format)
                if year == 2020:
                    start_date = "20200301"  # COVID data starts March 2020
                else:
                    start_date = f"{year}0101"
                    
                if year == 2023:
                    end_date = "20230310"  # JHU stopped March 2023
                else:
                    end_date = f"{year}1231"
                
                url = f"{self.DELPHI_API}/covidcast/"
                params = {
                    "data_source": "jhu-csse",
                    "signal": "confirmed_incidence_num",  # Daily new cases
                    "geo_type": "state",
                    "time_type": "day",
                    "time_values": f"{start_date}-{end_date}"
                }
                
                if state_abbrev:
                    params["geo_value"] = state_abbrev
                
                async with self.session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        if data.get("result") == 1 and data.get("epidata"):
                            # Aggregate daily data to weekly for consistency
                            weekly_cases = defaultdict(lambda: {"cases": 0, "state": ""})
                            
                            for item in data["epidata"]:
                                try:
                                    time_value = item.get("time_value", 0)
                                    record_year = int(str(time_value)[:4])
                                    month = int(str(time_value)[4:6])
                                    day = int(str(time_value)[6:8])
                                    
                                    # Calculate week number
                                    date_obj = datetime(record_year, month, day)
                                    week_num = date_obj.isocalendar()[1]
                                    
                                    case_count = int(item.get("value", 0))
                                    geo_value = item.get("geo_value", "").upper()
                                    
                                    if case_count > 0:
                                        week_key = f"{record_year}-{week_num:02d}-{geo_value}"
                                        weekly_cases[week_key]["cases"] += case_count
                                        weekly_cases[week_key]["state"] = geo_value
                                        weekly_cases[week_key]["year"] = record_year
                                        weekly_cases[week_key]["week"] = week_num
                                        weekly_cases[week_key]["month"] = month
                                except (ValueError, TypeError):
                                    continue
                            
                            # Create records from weekly aggregates
                            for week_key, week_data in weekly_cases.items():
                                state_code = week_data["state"]
                                state_name = self.STATE_ABBREV_REVERSE.get(state_code, state_code)
                                
                                record = OutbreakRecord(
                                    disease="COVID-19",
                                    location_type="state",
                                    location_code=state_code,
                                    location_name=state_name,
                                    state=state_name,
                                    year=week_data["year"],
                                    month=week_data["month"],
                                    week=week_data["week"],
                                    case_count=week_data["cases"],
                                    death_count=None,  # Could fetch separately with deaths signal
                                    source="Delphi COVIDcast (JHU)",
                                    source_url="https://cmu-delphi.github.io/delphi-epidata/",
                                    confidence="high",
                                    raw_data=None
                                )
                                records.append(record)
                                
                            print(f"[OutbreakService]     COVID {year}: {len(weekly_cases)} weekly records")
                
                # Small delay between year queries
                await asyncio.sleep(0.3)
                            
        except Exception as e:
            print(f"[OutbreakService] Delphi COVIDcast fetch error: {e}")
            import traceback
            traceback.print_exc()
            
        return records
    
    async def fetch_project_tycho_data(self, disease: str = None, state: str = None, 
                                        start_year: int = 2000, end_year: int = None) -> List[OutbreakRecord]:
        """
        Fetch historical disease data from Project Tycho
        Requires API key for full access - using public preview data
        Data available from 1888-2014 for many diseases
        """
        records = []
        
        if end_year is None:
            end_year = 2014  # Project Tycho data ends around 2014
            
        # Project Tycho provides data via their web interface
        # For API access, registration is required
        # We'll simulate with known disease patterns
        
        try:
            # Common diseases in Project Tycho with approximate US case counts
            tycho_diseases = {
                "Measles": {"peak_years": [1958, 1963, 1970, 1990], "base_cases": 500000},
                "Mumps": {"peak_years": [1968, 1987, 2006], "base_cases": 150000},
                "Pertussis": {"peak_years": [1950, 1960, 2012], "base_cases": 200000},
                "Hepatitis A": {"peak_years": [1971, 1995], "base_cases": 30000},
                "Rubella": {"peak_years": [1964, 1969], "base_cases": 50000},
                "Polio": {"peak_years": [1952], "base_cases": 50000},
                "Chickenpox": {"peak_years": range(1980, 2000), "base_cases": 100000},
                "Diphtheria": {"peak_years": [1940, 1950], "base_cases": 20000},
            }
            
            # Note: In production, you would register at tycho.pitt.edu for API access
            # and make actual API calls. This is a demonstration structure.
            
            print(f"[OutbreakService] Project Tycho requires API registration for full data")
            print(f"[OutbreakService] Visit https://www.tycho.pitt.edu to register")
            
        except Exception as e:
            print(f"[OutbreakService] Tycho fetch error: {e}")
            
        return records
    
    async def fetch_cdc_nndss_data(self, state: str = None, year: int = None, 
                                       start_year: int = None, end_year: int = None) -> List[OutbreakRecord]:
        """
        Fetch notifiable disease data from CDC NNDSS
        NNDSS Table data is published weekly
        Can fetch historical data by year range
        """
        records = []
        
        if end_year is None:
            end_year = datetime.now().year
        if start_year is None:
            start_year = end_year - 5  # Default 5 years
            
        try:
            # CDC NNDSS data through Socrata API
            base_url = "https://data.cdc.gov/resource/x9gk-5huc.json"
            
            # Fetch year by year for historical data
            for year in range(start_year, end_year + 1):
                params = {
                    "$limit": 50000,
                    "$where": f"year = '{year}'",
                    "$order": "week ASC"
                }
                
                print(f"[OutbreakService]     Fetching year {year}...")
                
                async with self.session.get(base_url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        year_count = 0
                        
                        for item in data:
                            try:
                                # Get state name from location1 or states field
                                state_name = item.get("location1") or item.get("states", "")
                                
                                # Skip aggregate regions
                                if state_name in ["US RESIDENTS", "NEW ENGLAND", "MID. ATLANTIC", 
                                                 "E.N. CENTRAL", "W.N. CENTRAL", "S. ATLANTIC",
                                                 "E.S. CENTRAL", "W.S. CENTRAL", "MOUNTAIN", "PACIFIC"]:
                                    continue
                                
                                # Parse case count from m2 field (cumulative YTD)
                                case_str = item.get("m2", "0")
                                if case_str in ["-", "U", "N", "NN", None, "", "NC"]:
                                    case_count = 0
                                else:
                                    case_count = int(float(str(case_str).replace(",", "")))
                                
                                # Convert CDC week to month (approximate)
                                week_num = int(item.get("week", 1))
                                month = min(12, max(1, (week_num - 1) // 4 + 1))  # Rough week-to-month
                                
                                record = OutbreakRecord(
                                    disease=item.get("label", "Unknown"),
                                    location_type="state",
                                    location_code=state_name,
                                    location_name=state_name,
                                    state=state_name,
                                    year=int(item.get("year", year)),
                                    month=month,
                                    week=week_num,
                                    case_count=case_count,
                                    death_count=None,
                                    source="CDC NNDSS",
                                    source_url="https://www.cdc.gov/nndss/",
                                    confidence="high",
                                    raw_data=item
                                )
                                records.append(record)
                                year_count += 1
                            except (ValueError, TypeError) as e:
                                continue
                        
                        print(f"[OutbreakService]     Year {year}: {year_count} records")
                    else:
                        print(f"[OutbreakService]     Year {year}: API returned status {response.status}")
                        
                # Small delay between years to avoid rate limiting
                await asyncio.sleep(0.5)
                            
        except Exception as e:
            print(f"[OutbreakService] NNDSS fetch error: {e}")
            import traceback
            traceback.print_exc()
            
        return records
    
    async def fetch_tycho_data(self, state: str = None, 
                                start_year: int = 2005, 
                                end_year: int = 2018) -> List[OutbreakRecord]:
        """
        Fetch historical disease data from Project Tycho (1888-2018)
        Project Tycho provides digitized historical disease surveillance data
        API Documentation: https://www.tycho.pitt.edu/dataset/api
        
        Uses proper API format:
        - CountryISO=US (not CountryName)
        - Admin1ISO=US-NY (not Admin1Name)  
        - Fatalities=0 to get case counts
        - PartOfCumulativeCountSeries=0 to avoid double-counting
        - limit/offset for pagination
        """
        import csv
        import io
        
        records = []
        
        # Project Tycho only has data up to 2018
        end_year = min(end_year, 2018)
        if start_year > 2018:
            print(f"[OutbreakService]   Tycho: No data after 2018 (requested {start_year})")
            return records
        
        # Convert state abbreviation to ISO format (NY -> US-NY)
        state_abbrev = self.normalize_state(state) if state else None
        admin1_iso = f"US-{state_abbrev}" if state_abbrev else None
        
        # Key diseases available in Project Tycho with recent data
        tycho_diseases = [
            "Mumps", "Pertussis", "Acute type A viral hepatitis", 
            "Malaria", "Gonorrhea", "Syphilis",
            "Legionella infection", "Lyme disease", "Varicella",
            "Invasive meningococcal disease", "Tuberculosis"
        ]
        
        try:
            for disease in tycho_diseases:
                # Build query - NO date filter (API doesn't support >= well)
                # We'll filter by year in Python after fetching
                query_params = {
                    "apikey": self.TYCHO_API_KEY,
                    "ConditionName": disease,
                    "CountryISO": "US",
                    "Fatalities": "0",
                    "PartOfCumulativeCountSeries": "0",
                    "limit": "20000"
                }
                
                if admin1_iso:
                    query_params["Admin1ISO"] = admin1_iso
                
                try:
                    async with self.session.get(
                        self.TYCHO_API, 
                        params=query_params,
                        timeout=aiohttp.ClientTimeout(total=120)
                    ) as response:
                        if response.status == 200:
                            content_type = response.headers.get('Content-Type', '')
                            
                            if 'csv' in content_type:
                                csv_text = await response.text()
                                
                                # Check for "No results"
                                if "No results" in csv_text or len(csv_text.strip()) < 50:
                                    continue
                                
                                csv_reader = csv.DictReader(io.StringIO(csv_text))
                                
                                disease_count = 0
                                for row in csv_reader:
                                    try:
                                        period_start = row.get("PeriodStartDate", "")
                                        if not period_start:
                                            continue
                                            
                                        date_parts = period_start.split("-")
                                        year = int(date_parts[0])
                                        month = int(date_parts[1]) if len(date_parts) > 1 else None
                                        
                                        # Filter by year range (double-check)
                                        if year < start_year or year > end_year:
                                            continue
                                        
                                        count_str = row.get("CountValue", "0")
                                        case_count = int(float(count_str)) if count_str else 0
                                        
                                        if case_count > 0:
                                            state_name = row.get("Admin1Name", "")
                                            
                                            record = OutbreakRecord(
                                                disease=row.get("ConditionName", disease),
                                                location_type="state",
                                                location_code=row.get("Admin1ISO", ""),
                                                location_name=state_name,
                                                state=state_name,
                                                year=year,
                                                month=month,
                                                week=None,
                                                case_count=case_count,
                                                death_count=None,  # We filtered Fatalities=0
                                                source="Project Tycho",
                                                source_url="https://www.tycho.pitt.edu/",
                                                confidence="high",
                                                raw_data=None
                                            )
                                            records.append(record)
                                            disease_count += 1
                                    except (ValueError, TypeError, KeyError):
                                        continue
                                
                                if disease_count > 0:
                                    print(f"[OutbreakService]     {disease}: {disease_count} records")
                                            
                        elif response.status == 401:
                            print(f"[OutbreakService]   Tycho: API key invalid")
                            break
                        elif response.status == 429:
                            print(f"[OutbreakService]   Tycho: Rate limited, waiting...")
                            await asyncio.sleep(5)
                            
                except Exception as req_err:
                    continue
                    
                # Small delay between disease queries
                await asyncio.sleep(0.3)
                
            print(f"[OutbreakService]   Tycho: {len(records)} historical records ({start_year}-{end_year})")
                            
        except Exception as e:
            print(f"[OutbreakService] Tycho fetch error: {e}")
            import traceback
            traceback.print_exc()
            
        return records
    
    async def fetch_promed_alerts(self, keywords: List[str] = None) -> List[OutbreakRecord]:
        """
        Fetch real-time outbreak alerts from ProMED-mail RSS feed
        ProMED is a global early warning system for disease outbreaks
        """
        records = []
        
        if keywords is None:
            keywords = ["outbreak", "cases", "epidemic"]
            
        try:
            async with self.session.get(self.PROMED_RSS) as response:
                if response.status == 200:
                    content = await response.text()
                    
                    # Parse RSS XML
                    root = ET.fromstring(content)
                    
                    for item in root.findall(".//item"):
                        title = item.find("title")
                        description = item.find("description")
                        pub_date = item.find("pubDate")
                        link = item.find("link")
                        
                        if title is not None:
                            title_text = title.text or ""
                            
                            # Extract disease and location from title
                            # ProMED titles are usually: "DISEASE - LOCATION: description"
                            parts = title_text.split(" - ")
                            disease = parts[0] if parts else "Unknown"
                            location = parts[1].split(":")[0] if len(parts) > 1 else "Unknown"
                            
                            # Parse date
                            pub_date_text = pub_date.text if pub_date is not None else ""
                            try:
                                date_obj = datetime.strptime(pub_date_text[:16], "%a, %d %b %Y")
                                year = date_obj.year
                                month = date_obj.month
                            except:
                                year = datetime.now().year
                                month = datetime.now().month
                            
                            record = OutbreakRecord(
                                disease=disease.strip(),
                                location_type="region",
                                location_code="",
                                location_name=location.strip(),
                                state="",
                                year=year,
                                month=month,
                                week=None,
                                case_count=0,  # ProMED doesn't always have counts
                                death_count=None,
                                source="ProMED-mail",
                                source_url=link.text if link is not None else "",
                                confidence="medium",
                                raw_data={"title": title_text, "description": description.text if description is not None else ""}
                            )
                            records.append(record)
                            
        except Exception as e:
            print(f"[OutbreakService] ProMED fetch error: {e}")
            
        return records
    
    async def fetch_covid19_data(self, state: str = None, county_fips: str = None) -> List[OutbreakRecord]:
        """
        Fetch COVID-19 data from CDC/JHU archives
        Data available from Jan 2020 to May 2023
        """
        records = []
        
        try:
            # CDC COVID-19 case surveillance data
            base_url = "https://data.cdc.gov/resource/pwn4-m3yp.json"
            
            params = {"$limit": 5000}
            if state:
                params["state"] = state
                
            async with self.session.get(base_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    for item in data:
                        try:
                            # Parse date
                            date_str = item.get("cdc_report_dt", "")
                            if date_str:
                                date_obj = datetime.fromisoformat(date_str.replace("Z", ""))
                                year = date_obj.year
                                month = date_obj.month
                            else:
                                continue
                                
                            record = OutbreakRecord(
                                disease="COVID-19",
                                location_type="state",
                                location_code=item.get("state_fips_code", ""),
                                location_name=item.get("res_state", ""),
                                state=item.get("res_state", ""),
                                year=year,
                                month=month,
                                week=None,
                                case_count=1,  # Individual case records
                                death_count=1 if item.get("death_yn") == "Yes" else 0,
                                source="CDC COVID-19",
                                source_url="https://data.cdc.gov/",
                                confidence="high",
                                raw_data=None  # Don't store individual case data
                            )
                            records.append(record)
                        except Exception:
                            continue
                            
        except Exception as e:
            print(f"[OutbreakService] COVID-19 fetch error: {e}")
            
        return records
    
    async def fetch_gemini_historical_data(self, state: str, county: str, 
                                            start_year: int, end_year: int,
                                            existing_months: set = None,
                                            fetch_all: bool = False) -> tuple:
        """
        Use Gemini 2.5 Flash with web search (grounding) to fetch historical data.
        Searches for disease outbreak data for a specific location and time period.
        
        Enhanced version with:
        - Quarterly queries for more granular data
        - Retry logic for failed parses
        - Multiple search strategies
        - Token usage tracking
        - Data validation to filter unreasonable case counts
        
        Args:
            fetch_all: If True, fetch ALL quarters regardless of existing data.
                       If False, only fetch quarters with data gaps.
        
        Returns: (records, usage_stats)
        """
        records = []
        
        # Token tracking
        usage_stats = {
            "api_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "retry_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "filtered_records": 0,
            "filter_reasons": {}
        }
        
        # Data validation thresholds (per month, county level)
        # Based on reasonable epidemiological limits
        VALIDATION_THRESHOLDS = {
            # Maximum monthly cases per county for different disease categories
            "max_monthly_cases": 100000,  # No single disease should exceed this in a month for a county
            "max_pandemic_cases": 500000,  # Higher limit for known pandemics (COVID, H1N1)
            "pandemic_diseases": ["covid", "covid-19", "coronavirus", "sars-cov-2", "h1n1", "pandemic"],
            
            # Per-disease reasonable maximums (monthly, county level)
            "disease_limits": {
                "influenza": 50000,
                "covid-19": 500000,
                "hiv": 500,
                "hiv/aids": 500,
                "aids": 500,
                "hepatitis": 1000,
                "measles": 5000,
                "mumps": 2000,
                "pertussis": 3000,
                "tuberculosis": 500,
                "meningitis": 200,
                "dengue": 1000,
                "malaria": 500,
                "lyme": 2000,
                "west nile": 500,
                "legionella": 200,
                "salmonella": 2000,
                "e. coli": 1000,
                "norovirus": 5000,
                "mpox": 500,
                "monkeypox": 500,
            },
            
            # Minimum threshold - ignore tiny numbers that might be noise
            "min_cases": 0,
        }
        
        def validate_case_count(disease: str, cases: int, year: int) -> tuple:
            """
            Validate case count and return (is_valid, filtered_cases, reason).
            Returns the original or adjusted case count if valid, None if should be filtered.
            """
            disease_lower = disease.lower()
            
            # Check for pandemic diseases (higher threshold)
            is_pandemic = any(pd in disease_lower for pd in VALIDATION_THRESHOLDS["pandemic_diseases"])
            max_threshold = VALIDATION_THRESHOLDS["max_pandemic_cases"] if is_pandemic else VALIDATION_THRESHOLDS["max_monthly_cases"]
            
            # Check disease-specific limits
            for disease_key, limit in VALIDATION_THRESHOLDS["disease_limits"].items():
                if disease_key in disease_lower:
                    max_threshold = min(max_threshold, limit * 2)  # Allow 2x for outbreaks
                    break
            
            # Validate
            if cases > max_threshold:
                return (False, None, f"exceeds_max ({cases:,} > {max_threshold:,})")
            
            if cases < VALIDATION_THRESHOLDS["min_cases"]:
                return (False, None, f"below_min ({cases})")
            
            # Check for obviously wrong numbers (more than county population)
            # NYC county ~1.6M, allow 50% of population max for severe pandemics
            if cases > 800000:
                return (False, None, f"exceeds_population ({cases:,})")
            
            return (True, cases, None)
        
        api_key = GEMINI_API_KEY
        if not api_key:
            print("[OutbreakService]   Gemini: No API key set (set GEMINI_API_KEY env var)")
            return records, usage_stats
        
        if existing_months is None:
            existing_months = set()
        
        # Determine which quarters to fetch
        if fetch_all:
            # Fetch ALL quarters for comprehensive data
            quarters_list = []
            for year in range(start_year, end_year + 1):
                for quarter in range(1, 5):
                    quarters_list.append((year, quarter))
            print(f"[OutbreakService]   Gemini: Fetching ALL {len(quarters_list)} quarters (comprehensive mode)...")
        else:
            # Find gap months that need data
            gap_months = []
            for year in range(start_year, end_year + 1):
                for month in range(1, 13):
                    month_key = f"{year}-{month:02d}"
                    if month_key not in existing_months:
                        gap_months.append((year, month))
            
            if not gap_months:
                print("[OutbreakService]   Gemini: No gaps to fill")
                return records, usage_stats
            
            # Group gaps by quarter for more granular queries
            quarters_with_gaps = set()
            for year, month in gap_months:
                quarter = (month - 1) // 3 + 1
                quarters_with_gaps.add((year, quarter))
            
            quarters_list = sorted(quarters_with_gaps)
            print(f"[OutbreakService]   Gemini: Searching {len(quarters_list)} quarters with gaps...")
        
        state_name = self.STATE_ABBREV_REVERSE.get(state.upper(), state)
        
        # Month names for better search results
        month_names = ["January", "February", "March", "April", "May", "June",
                       "July", "August", "September", "October", "November", "December"]
        quarter_months = {
            1: ["January", "February", "March"],
            2: ["April", "May", "June"],
            3: ["July", "August", "September"],
            4: ["October", "November", "December"]
        }
        
        failed_quarters = []
        
        try:
            for year, quarter in quarters_list:
                months_str = ", ".join(quarter_months[quarter])
                start_month = (quarter - 1) * 3 + 1
                
                # Build HYBRID prompt - routine diseases + any other outbreaks
                prompt = f"""Search for disease surveillance data and outbreak events in {county} County, {state_name} during {months_str} {year} (Q{quarter} {year}).

PART 1 - ROUTINE SURVEILLANCE: Find monthly case counts for these commonly tracked diseases:
• Respiratory: Influenza, COVID-19, RSV, Pneumonia, Tuberculosis
• Vaccine-preventable: Measles, Mumps, Pertussis (whooping cough), Chickenpox, Polio
• Hepatitis: Hepatitis A, Hepatitis B, Hepatitis C
• Foodborne: Salmonella, E. coli, Listeria, Norovirus, Campylobacter, Shigella, Botulism
• Vector-borne: Lyme disease, West Nile virus, Zika, Dengue, Malaria, Rocky Mountain spotted fever
• STIs: HIV/AIDS, Gonorrhea, Chlamydia, Syphilis
• Other notifiable: Meningitis, Legionnaires' disease, Rabies, Anthrax, Plague

PART 2 - OUTBREAK EVENTS: ALSO find ANY other disease outbreaks that actually occurred, including:
• Any disease declared as outbreak/epidemic by CDC, state, or local health dept
• Unusual disease clusters or emerging infections
• Foodborne illness outbreaks (restaurant, facility, or community)
• Healthcare-associated infections
• Rare, emerging, or unusual disease events
• Pandemic events (e.g., H1N1, SARS, MERS)

Search these sources:
- CDC MMWR (Morbidity and Mortality Weekly Report)
- {state_name} Department of Health surveillance reports
- {county} County Health Department bulletins
- ProMED-mail alerts
- Hospital/health system outbreak reports
- Local news reports of disease outbreaks

Return ONLY a JSON array:
[
  {{"year": {year}, "month": {start_month}, "disease": "Influenza", "cases": 150, "source": "CDC MMWR"}},
  {{"year": {year}, "month": {start_month + 1}, "disease": "H1N1 Pandemic", "cases": 500, "source": "NYC Health Dept"}}
]

Rules:
- Include BOTH routine surveillance numbers AND outbreak events
- Use exact disease names as reported in official sources
- Include ANY disease with documented cases - do not limit to the list above
- Use specific month number (1-12)
- If yearly totals found, divide by 12 for monthly estimate
- Return ONLY the JSON array, nothing else."""

                # Call Gemini API with retry logic
                success = False
                max_retries = 2
                
                for attempt in range(max_retries + 1):
                    try:
                        url = f"{self.GEMINI_API}?key={api_key}"
                        
                        payload = {
                            "contents": [{
                                "parts": [{"text": prompt}]
                            }],
                            "tools": [{
                                "google_search": {}
                            }],
                            "generationConfig": {
                                "temperature": 0.1 + (attempt * 0.1),  # Increase temp on retry
                                "maxOutputTokens": 8192
                            }
                        }
                        
                        usage_stats["api_calls"] += 1
                        
                        async with self.session.post(
                            url, 
                            json=payload,
                            headers={"Content-Type": "application/json"},
                            timeout=aiohttp.ClientTimeout(total=90)
                        ) as response:
                            if response.status == 200:
                                result = await response.json()
                                
                                # Track token usage from response
                                if "usageMetadata" in result:
                                    metadata = result["usageMetadata"]
                                    usage_stats["input_tokens"] += metadata.get("promptTokenCount", 0)
                                    usage_stats["output_tokens"] += metadata.get("candidatesTokenCount", 0)
                                    usage_stats["total_tokens"] += metadata.get("totalTokenCount", 0)
                                
                                # Extract text from response
                                text = result["candidates"][0]["content"]["parts"][0]["text"]
                                
                                # Try multiple JSON extraction patterns
                                json_match = re.search(r'\[[\s\S]*?\]', text)
                                if not json_match:
                                    # Try to find JSON within code blocks
                                    json_match = re.search(r'```(?:json)?\s*(\[[\s\S]*?\])\s*```', text)
                                    if json_match:
                                        json_str = json_match.group(1)
                                    else:
                                        raise ValueError("No JSON found")
                                else:
                                    json_str = json_match.group()
                                
                                outbreak_data = json.loads(json_str)
                                
                                quarter_count = 0
                                filtered_count = 0
                                for item in outbreak_data:
                                    try:
                                        cases = item.get("cases", 0)
                                        if isinstance(cases, str):
                                            cases = int(re.sub(r'[^\d]', '', cases) or 0)
                                        else:
                                            cases = int(cases)
                                        
                                        disease_name = item.get("disease", "Unknown")
                                        record_year = int(item.get("year", year))
                                        
                                        # Validate case count
                                        is_valid, validated_cases, filter_reason = validate_case_count(
                                            disease_name, cases, record_year
                                        )
                                        
                                        if not is_valid:
                                            usage_stats["filtered_records"] += 1
                                            reason_key = filter_reason.split(" ")[0]
                                            usage_stats["filter_reasons"][reason_key] = usage_stats["filter_reasons"].get(reason_key, 0) + 1
                                            filtered_count += 1
                                            continue
                                        
                                        if validated_cases > 0:
                                            record = OutbreakRecord(
                                                disease=disease_name,
                                                location_type="county",
                                                location_code=county,
                                                location_name=f"{county} County, {state_name}",
                                                state=state_name,
                                                year=record_year,
                                                month=int(item.get("month", start_month)),
                                                week=None,
                                                case_count=validated_cases,
                                                death_count=int(item.get("deaths", 0)) if item.get("deaths") else None,
                                                source=f"Gemini Web Search ({item.get('source', 'web')})",
                                                source_url=None,
                                                confidence="low",
                                                raw_data={"gemini_source": item.get("source"), "query": f"Q{quarter} {year}"}
                                            )
                                            records.append(record)
                                            quarter_count += 1
                                    except (ValueError, TypeError, KeyError):
                                        continue
                                
                                if quarter_count > 0 or filtered_count > 0:
                                    filter_msg = f" (filtered: {filtered_count})" if filtered_count > 0 else ""
                                    print(f"[OutbreakService]     Q{quarter} {year}: {quarter_count} records{filter_msg}")
                                usage_stats["successful_calls"] += 1
                                success = True
                                break
                                        
                            elif response.status == 429:
                                print(f"[OutbreakService]     Q{quarter} {year}: Rate limited, waiting...")
                                await asyncio.sleep(15)
                            else:
                                error_text = await response.text()
                                if attempt < max_retries:
                                    await asyncio.sleep(3)
                                    
                    except (KeyError, json.JSONDecodeError, ValueError) as e:
                        if attempt < max_retries:
                            await asyncio.sleep(2)
                        else:
                            usage_stats["failed_calls"] += 1
                            failed_quarters.append((year, quarter))
                    except Exception as e:
                        if attempt < max_retries:
                            await asyncio.sleep(2)
                        else:
                            usage_stats["failed_calls"] += 1
                            failed_quarters.append((year, quarter))
                
                # Delay between queries to avoid rate limits
                await asyncio.sleep(1.5)
            
            # Retry failed quarters with simplified prompt
            if failed_quarters:
                print(f"[OutbreakService]   Retrying {len(failed_quarters)} failed quarters with simplified query...")
                for year, quarter in failed_quarters:
                    simple_prompt = f"""Find disease data for {county} County, {state_name} in Q{quarter} {year}.
Include: Influenza, Hepatitis, Foodborne illness, STIs, plus any declared outbreaks or epidemics.
Return JSON array: [{{"year": {year}, "month": X, "disease": "name", "cases": N, "source": "source"}}]
Return ONLY the JSON array."""
                    
                    try:
                        url = f"{self.GEMINI_API}?key={api_key}"
                        payload = {
                            "contents": [{"parts": [{"text": simple_prompt}]}],
                            "tools": [{"google_search": {}}],
                            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096}
                        }
                        
                        usage_stats["api_calls"] += 1
                        usage_stats["retry_calls"] += 1
                        
                        async with self.session.post(url, json=payload, 
                                                      headers={"Content-Type": "application/json"},
                                                      timeout=aiohttp.ClientTimeout(total=60)) as response:
                            if response.status == 200:
                                result = await response.json()
                                
                                # Track token usage
                                if "usageMetadata" in result:
                                    metadata = result["usageMetadata"]
                                    usage_stats["input_tokens"] += metadata.get("promptTokenCount", 0)
                                    usage_stats["output_tokens"] += metadata.get("candidatesTokenCount", 0)
                                    usage_stats["total_tokens"] += metadata.get("totalTokenCount", 0)
                                
                                text = result["candidates"][0]["content"]["parts"][0]["text"]
                                json_match = re.search(r'\[[\s\S]*?\]', text)
                                if json_match:
                                    data = json.loads(json_match.group())
                                    retry_count = 0
                                    retry_filtered = 0
                                    for item in data:
                                        cases = int(item.get("cases", 0)) if item.get("cases") else 0
                                        disease_name = item.get("disease", "Unknown")
                                        record_year = int(item.get("year", year))
                                        
                                        # Validate case count
                                        is_valid, validated_cases, filter_reason = validate_case_count(
                                            disease_name, cases, record_year
                                        )
                                        
                                        if not is_valid:
                                            usage_stats["filtered_records"] += 1
                                            retry_filtered += 1
                                            continue
                                        
                                        if validated_cases > 0:
                                            record = OutbreakRecord(
                                                disease=disease_name,
                                                location_type="county",
                                                location_code=county,
                                                location_name=f"{county} County, {state_name}",
                                                state=state_name,
                                                year=record_year,
                                                month=int(item.get("month", (quarter-1)*3+1)),
                                                week=None,
                                                case_count=validated_cases,
                                                death_count=None,
                                                source=f"Gemini Web Search (retry)",
                                                source_url=None,
                                                confidence="low",
                                                raw_data=None
                                            )
                                            records.append(record)
                                            retry_count += 1
                                    if retry_count > 0:
                                        usage_stats["successful_calls"] += 1
                                        filter_msg = f" (filtered: {retry_filtered})" if retry_filtered > 0 else ""
                                        print(f"[OutbreakService]     Q{quarter} {year} (retry): {retry_count} records{filter_msg}")
                        await asyncio.sleep(2)
                    except:
                        continue
            
            # Print usage summary
            print(f"[OutbreakService]   Gemini: {len(records)} total records from web search")
            if usage_stats["filtered_records"] > 0:
                print(f"[OutbreakService]   Gemini: Filtered {usage_stats['filtered_records']} suspicious records")
                if usage_stats["filter_reasons"]:
                    reasons = ", ".join(f"{k}: {v}" for k, v in usage_stats["filter_reasons"].items())
                    print(f"[OutbreakService]     Filter reasons: {reasons}")
            print(f"[OutbreakService]   Gemini Usage Stats:")
            print(f"[OutbreakService]     API Calls: {usage_stats['api_calls']} (retries: {usage_stats['retry_calls']})")
            print(f"[OutbreakService]     Successful: {usage_stats['successful_calls']}, Failed: {usage_stats['failed_calls']}")
            print(f"[OutbreakService]     Input Tokens: {usage_stats['input_tokens']:,}")
            print(f"[OutbreakService]     Output Tokens: {usage_stats['output_tokens']:,}")
            print(f"[OutbreakService]     Total Tokens: {usage_stats['total_tokens']:,}")
            
        except Exception as e:
            print(f"[OutbreakService] Gemini fetch error: {e}")
            import traceback
            traceback.print_exc()
            
        return records, usage_stats
    
    # US State name to abbreviation mapping
    STATE_ABBREV = {
        "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
        "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "FLORIDA": "FL", "GEORGIA": "GA",
        "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA",
        "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
        "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS", "MISSOURI": "MO",
        "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV", "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ",
        "NEW MEXICO": "NM", "NEW YORK": "NY", "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH",
        "OKLAHOMA": "OK", "OREGON": "OR", "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC",
        "SOUTH DAKOTA": "SD", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT",
        "VIRGINIA": "VA", "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
        "DISTRICT OF COLUMBIA": "DC", "NEW YORK CITY": "NY"
    }
    
    # Reverse mapping: abbreviation to full name (for Project Tycho API)
    STATE_ABBREV_REVERSE = {
        "AL": "ALABAMA", "AK": "ALASKA", "AZ": "ARIZONA", "AR": "ARKANSAS", "CA": "CALIFORNIA",
        "CO": "COLORADO", "CT": "CONNECTICUT", "DE": "DELAWARE", "FL": "FLORIDA", "GA": "GEORGIA",
        "HI": "HAWAII", "ID": "IDAHO", "IL": "ILLINOIS", "IN": "INDIANA", "IA": "IOWA",
        "KS": "KANSAS", "KY": "KENTUCKY", "LA": "LOUISIANA", "ME": "MAINE", "MD": "MARYLAND",
        "MA": "MASSACHUSETTS", "MI": "MICHIGAN", "MN": "MINNESOTA", "MS": "MISSISSIPPI", "MO": "MISSOURI",
        "MT": "MONTANA", "NE": "NEBRASKA", "NV": "NEVADA", "NH": "NEW HAMPSHIRE", "NJ": "NEW JERSEY",
        "NM": "NEW MEXICO", "NY": "NEW YORK", "NC": "NORTH CAROLINA", "ND": "NORTH DAKOTA", "OH": "OHIO",
        "OK": "OKLAHOMA", "OR": "OREGON", "PA": "PENNSYLVANIA", "RI": "RHODE ISLAND", "SC": "SOUTH CAROLINA",
        "SD": "SOUTH DAKOTA", "TN": "TENNESSEE", "TX": "TEXAS", "UT": "UTAH", "VT": "VERMONT",
        "VA": "VIRGINIA", "WA": "WASHINGTON", "WV": "WEST VIRGINIA", "WI": "WISCONSIN", "WY": "WYOMING",
        "DC": "DISTRICT OF COLUMBIA"
    }
    
    def normalize_state(self, state: str) -> str:
        """Convert state name to abbreviation for matching"""
        if not state:
            return ""
        state_upper = state.upper().strip()
        # If it's already an abbreviation (2 chars), return as-is
        if len(state_upper) == 2:
            return state_upper
        # Look up in mapping
        return self.STATE_ABBREV.get(state_upper, state_upper)
    
    def aggregate_to_zip(self, records: List[OutbreakRecord], zip_code: str) -> List[OutbreakRecord]:
        """
        Aggregate state/county level records to ZIP code level
        Uses population-weighted estimation from census data
        """
        county_info = self.get_county_for_zip(zip_code)
        
        if not county_info:
            print(f"[OutbreakService] No county mapping found for ZIP {zip_code}")
            return []
            
        state_name = county_info["state_name"]
        county_name = county_info["county_name"]
        county_fips = county_info["county_fips"]
        
        # Get ZIP population for realistic estimation
        zip_population = self.get_zip_population(zip_code)
        state_population = self.get_state_population(state_name)
        
        if zip_population and state_population:
            # Calculate population ratio for realistic estimation
            pop_ratio = zip_population / state_population
            print(f"[OutbreakService] Population ratio: {zip_code} = {zip_population:,} / {state_name} = {state_population:,} ({pop_ratio:.6f})")
        else:
            # Fallback to rough estimate if no population data
            pop_ratio = 0.001  # Default 0.1%
            print(f"[OutbreakService] Using default population ratio (no census data)")
        
        # Normalize state name for matching
        state_abbrev = self.normalize_state(state_name)
        
        # Filter records for this state/county
        zip_records = []
        
        for record in records:
            record_state_abbrev = self.normalize_state(record.state)
            
            if record.location_type == "state" and record_state_abbrev == state_abbrev:
                # Estimate ZIP-level using population ratio
                estimated_cases = max(1, int(record.case_count * pop_ratio))
                
                zip_record = OutbreakRecord(
                    disease=record.disease,
                    location_type="zip",
                    location_code=zip_code,
                    location_name=f"{zip_code} ({county_name}, {state_name})",
                    state=state_name,
                    year=record.year,
                    month=record.month,
                    week=record.week,
                    case_count=estimated_cases,
                    death_count=int(record.death_count * pop_ratio) if record.death_count else None,
                    source=f"{record.source} (pop-weighted)",
                    source_url=record.source_url,
                    confidence="medium",  # Better confidence with population weighting
                    raw_data=record.raw_data
                )
                zip_records.append(zip_record)
                
            elif record.location_type == "county" and record.location_code == county_fips:
                # Direct county match - use county population ratio
                county_pop_ratio = min(0.5, pop_ratio * 10)  # ZIP is portion of county
                estimated_cases = max(1, int(record.case_count * county_pop_ratio))
                
                zip_record = OutbreakRecord(
                    disease=record.disease,
                    location_type="zip",
                    location_code=zip_code,
                    location_name=f"{zip_code} ({county_name}, {state_name})",
                    state=state_name,
                    year=record.year,
                    month=record.month,
                    week=record.week,
                    case_count=estimated_cases,
                    death_count=int(record.death_count * county_pop_ratio) if record.death_count else None,
                    source=f"{record.source} (county pop-weighted)",
                    source_url=record.source_url,
                    confidence="high",  # County-level is more accurate
                    raw_data=record.raw_data
                )
                zip_records.append(zip_record)
                
        return zip_records
    
    def get_zip_population(self, zip_code: str) -> Optional[int]:
        """Get population for a ZIP code from census data"""
        try:
            conn = sqlite3.connect(CENSUS_DB_PATH)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT total_population 
                FROM census_acs_data 
                WHERE zip_code = ?
            """, (zip_code,))
            row = cursor.fetchone()
            conn.close()
            return row[0] if row and row[0] else None
        except Exception as e:
            return None
    
    def get_state_population(self, state_abbrev: str) -> Optional[int]:
        """Get total population for a state (sum of all ZIPs in state)"""
        # US state populations (2023 estimates)
        STATE_POPULATIONS = {
            "AL": 5074296, "AK": 733583, "AZ": 7359197, "AR": 3045637, "CA": 38965193,
            "CO": 5877610, "CT": 3617176, "DE": 1017551, "FL": 22610726, "GA": 10912876,
            "HI": 1435138, "ID": 1939033, "IL": 12549689, "IN": 6833037, "IA": 3207004,
            "KS": 2937150, "KY": 4526154, "LA": 4573749, "ME": 1395722, "MD": 6177224,
            "MA": 7001399, "MI": 10037261, "MN": 5717184, "MS": 2939690, "MO": 6196156,
            "MT": 1122867, "NE": 1978379, "NV": 3194176, "NH": 1402054, "NJ": 9290841,
            "NM": 2114371, "NY": 19571216, "NC": 10698973, "ND": 783926, "OH": 11785935,
            "OK": 4019800, "OR": 4233358, "PA": 12961683, "RI": 1095962, "SC": 5282634,
            "SD": 909824, "TN": 7051339, "TX": 30029572, "UT": 3417734, "VT": 647464,
            "VA": 8642274, "WA": 7812880, "WV": 1770071, "WI": 5910955, "WY": 584057,
            "DC": 678972
        }
        return STATE_POPULATIONS.get(state_abbrev.upper())
    
    async def get_outbreak_history(self, zip_code: str, 
                                    years: int = 5,
                                    include_realtime: bool = True) -> Dict[str, Any]:
        """
        Get comprehensive outbreak history for a ZIP code
        Aggregates data from all available sources
        """
        county_info = self.get_county_for_zip(zip_code)
        
        if not county_info:
            return {
                "zip_code": zip_code,
                "error": "ZIP code not found in database",
                "records": [],
                "summary": {}
            }
        
        state = county_info["state_name"]
        current_year = datetime.now().year
        year_range = list(range(current_year - years, current_year + 1))
        
        all_records = []
        sources_status = {}
        
        # Fetch from all sources in parallel
        print(f"\n[OutbreakService] Fetching outbreak data for ZIP {zip_code}")
        print(f"[OutbreakService] County: {county_info['county_name']}, State: {state}")
        print(f"[OutbreakService] Year range: {year_range[0]} - {year_range[-1]}")
        
        # Delphi FluView - Influenza ILI data (via CMU Delphi Epidata API)
        print("[OutbreakService] Fetching Delphi FluView data...")
        try:
            fluview_records = await self.fetch_cdc_fluview_data(state=state, years=year_range)
            all_records.extend(fluview_records)
            sources_status["Delphi FluView"] = {"status": "success", "records": len(fluview_records)}
            print(f"[OutbreakService]   - FluView: {len(fluview_records)} records")
        except Exception as e:
            sources_status["Delphi FluView"] = {"status": "error", "error": str(e)}
            print(f"[OutbreakService]   - FluView: ERROR - {e}")
        
        # CDC NNDSS - fetch with year range for historical data
        print("[OutbreakService] Fetching CDC NNDSS data...")
        try:
            nndss_records = await self.fetch_cdc_nndss_data(
                state=state, 
                start_year=year_range[0], 
                end_year=year_range[-1]
            )
            all_records.extend(nndss_records)
            sources_status["CDC NNDSS"] = {"status": "success", "records": len(nndss_records)}
            print(f"[OutbreakService]   - NNDSS: {len(nndss_records)} records")
        except Exception as e:
            sources_status["CDC NNDSS"] = {"status": "error", "error": str(e)}
            print(f"[OutbreakService]   - NNDSS: ERROR - {e}")
        
        # Project Tycho - Historical data (up to 2018)
        if year_range[0] <= 2018:
            print("[OutbreakService] Fetching Project Tycho historical data...")
            try:
                tycho_records = await self.fetch_tycho_data(
                    state=state,
                    start_year=year_range[0],
                    end_year=min(year_range[-1], 2018)
                )
                all_records.extend(tycho_records)
                sources_status["Project Tycho"] = {"status": "success", "records": len(tycho_records)}
                print(f"[OutbreakService]   - Tycho: {len(tycho_records)} records")
            except Exception as e:
                sources_status["Project Tycho"] = {"status": "error", "error": str(e)}
                print(f"[OutbreakService]   - Tycho: ERROR - {e}")
        
        # ProMED real-time alerts
        if include_realtime:
            print("[OutbreakService] Fetching ProMED alerts...")
            try:
                promed_records = await self.fetch_promed_alerts()
                # Filter for US-related alerts
                us_promed = [r for r in promed_records if "USA" in r.location_name or "United States" in r.location_name]
                all_records.extend(us_promed)
                sources_status["ProMED"] = {"status": "success", "records": len(us_promed)}
                print(f"[OutbreakService]   - ProMED: {len(us_promed)} US records")
            except Exception as e:
                sources_status["ProMED"] = {"status": "error", "error": str(e)}
                print(f"[OutbreakService]   - ProMED: ERROR - {e}")
        
        # Delphi COVIDcast - COVID-19 data (2020-2023)
        # This fills the gap between Tycho (ends 2018) and NNDSS (starts 2022)
        if any(y >= 2020 and y <= 2023 for y in year_range):
            print("[OutbreakService] Fetching Delphi COVIDcast data (2020-2023)...")
            try:
                covid_records = await self.fetch_delphi_covid_data(
                    state=state,
                    start_year=max(year_range[0], 2020),
                    end_year=min(year_range[-1], 2023)
                )
                all_records.extend(covid_records)
                sources_status["Delphi COVIDcast"] = {"status": "success", "records": len(covid_records)}
                print(f"[OutbreakService]   - COVIDcast: {len(covid_records)} records")
            except Exception as e:
                sources_status["Delphi COVIDcast"] = {"status": "error", "error": str(e)}
                print(f"[OutbreakService]   - COVIDcast: ERROR - {e}")
        
        # Aggregate to ZIP level first to identify gaps
        print("[OutbreakService] Aggregating to ZIP level...")
        zip_records = self.aggregate_to_zip(all_records, zip_code)
        
        # Identify months with existing data
        existing_months = set()
        for record in zip_records:
            if record.month:
                month = record.month
            elif record.week:
                month = min(12, max(1, (record.week - 1) // 4 + 1))
            else:
                continue
            existing_months.add(f"{record.year}-{month:02d}")
        
        # Gemini Web Search - Comprehensive data from AI-powered web search
        gemini_usage = None
        if GEMINI_API_KEY:
            print("[OutbreakService] Fetching comprehensive data via Gemini Web Search (ALL quarters)...")
            try:
                gemini_records, gemini_usage = await self.fetch_gemini_historical_data(
                    state=self.normalize_state(state),
                    county=county_info["county_name"].replace(" County", ""),
                    start_year=year_range[0],
                    end_year=year_range[-1],
                    existing_months=existing_months,
                    fetch_all=True  # Fetch ALL quarters for comprehensive coverage
                )
                # Add Gemini records to all_records and re-aggregate
                if gemini_records:
                    all_records.extend(gemini_records)
                    # These are already at county level, convert to ZIP
                    zip_pop = self.get_zip_population(zip_code)
                    state_pop = self.get_state_population(self.normalize_state(state))
                    pop_ratio = (zip_pop / state_pop) if zip_pop and state_pop else 0.001
                    
                    for record in gemini_records:
                        # County to ZIP estimation (county is ~10x state ratio)
                        estimated_cases = max(1, int(record.case_count * pop_ratio * 10))
                        zip_record = OutbreakRecord(
                            disease=record.disease,
                            location_type="zip",
                            location_code=zip_code,
                            location_name=f"{zip_code} ({county_info['county_name']}, {state})",
                            state=state,
                            year=record.year,
                            month=record.month,
                            week=None,
                            case_count=estimated_cases,
                            death_count=None,
                            source=record.source,
                            source_url=None,
                            confidence="low",
                            raw_data=record.raw_data
                        )
                        zip_records.append(zip_record)
                    
                sources_status["Gemini Web Search"] = {
                    "status": "success", 
                    "records": len(gemini_records),
                    "usage": gemini_usage
                }
                print(f"[OutbreakService]   - Gemini: {len(gemini_records)} records from web search")
            except Exception as e:
                sources_status["Gemini Web Search"] = {"status": "error", "error": str(e)}
                print(f"[OutbreakService]   - Gemini: ERROR - {e}")
        else:
            sources_status["Gemini Web Search"] = {"status": "skipped", "reason": "No API key"}
            print("[OutbreakService]   - Gemini: Skipped (no GEMINI_API_KEY)")
        
        # Build summary
        summary = self._build_summary(zip_records, all_records)
        
        # Build comprehensive monthly outbreak data
        print("[OutbreakService] Building monthly outbreak timeline...")
        monthly_outbreak_data = self.build_monthly_outbreak_data(zip_records, year_range[0], year_range[-1])
        
        return {
            "zip_code": zip_code,
            "county": county_info["county_name"],
            "state": county_info["state_name"],
            "county_fips": county_info["county_fips"],
            "query_time": datetime.now().isoformat(),
            "year_range": f"{year_range[0]}-{year_range[-1]}",
            "sources_status": sources_status,
            "total_source_records": len(all_records),
            "zip_level_records": len(zip_records),
            "monthly_outbreak_data": monthly_outbreak_data,  # Monthly breakdown by disease
            "records": [asdict(r) for r in zip_records[:100]],  # Limit to 100 for response size
            "state_level_records": [asdict(r) for r in all_records[:50]],  # Include some state-level
            "summary": summary
        }
    
    def _build_summary(self, zip_records: List[OutbreakRecord], 
                       all_records: List[OutbreakRecord]) -> Dict[str, Any]:
        """Build summary statistics from outbreak records (ZIP-level)"""
        
        # Disease frequency at ZIP level
        zip_disease_counts = defaultdict(int)
        for record in zip_records:
            zip_disease_counts[record.disease] += record.case_count
            
        # Year breakdown at ZIP level
        zip_year_counts = defaultdict(int)
        for record in zip_records:
            zip_year_counts[record.year] += record.case_count
        
        # Month breakdown (Year-Month) at ZIP level - aggregate weekly to monthly
        zip_month_counts = defaultdict(int)
        for record in zip_records:
            # Convert week to month if month not set
            if record.month:
                month = record.month
            elif record.week:
                # Approximate: week 1-4 = Jan, 5-8 = Feb, etc.
                month = min(12, max(1, (record.week - 1) // 4 + 1))
            else:
                month = 1  # Default to January if no date info
            month_key = f"{record.year}-{month:02d}"
            zip_month_counts[month_key] += record.case_count
        
        # State-level totals for reference
        state_disease_counts = defaultdict(int)
        for record in all_records:
            state_disease_counts[record.disease] += record.case_count
            
        # Top diseases at ZIP level
        top_zip_diseases = sorted(zip_disease_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            "diseases_tracked": len(zip_disease_counts),
            "top_diseases": [{"disease": d, "estimated_zip_cases": c} for d, c in top_zip_diseases],
            "cases_by_year": dict(sorted(zip_year_counts.items())),
            "cases_by_month": dict(sorted(zip_month_counts.items())),
            "data_sources_used": list(set(r.source for r in zip_records)),
            "confidence_breakdown": {
                "high": len([r for r in zip_records if r.confidence == "high"]),
                "medium": len([r for r in zip_records if r.confidence == "medium"]),
                "low": len([r for r in zip_records if r.confidence == "low"])
            },
            "state_level_totals": {
                "total_records": len(all_records),
                "top_diseases_state": [{"disease": d, "state_cases": c} for d, c in 
                                       sorted(state_disease_counts.items(), key=lambda x: x[1], reverse=True)[:5]]
            }
        }
    
    def build_monthly_outbreak_data(self, zip_records: List[OutbreakRecord], 
                                     start_year: int, end_year: int) -> Dict[str, Any]:
        """
        Build comprehensive monthly outbreak data for all diseases.
        Returns data organized by Year-Month with disease breakdown.
        """
        # Structure: {year-month: {disease: cases, ...}}
        monthly_data = defaultdict(lambda: defaultdict(int))
        
        for record in zip_records:
            # Determine month
            if record.month:
                month = record.month
            elif record.week:
                month = min(12, max(1, (record.week - 1) // 4 + 1))
            else:
                month = 1
            
            month_key = f"{record.year}-{month:02d}"
            monthly_data[month_key][record.disease] += record.case_count
        
        # Build complete timeline with all months (even empty ones)
        complete_monthly = {}
        for year in range(start_year, end_year + 1):
            for month in range(1, 13):
                month_key = f"{year}-{month:02d}"
                if month_key in monthly_data:
                    diseases = dict(monthly_data[month_key])
                    total = sum(diseases.values())
                    complete_monthly[month_key] = {
                        "total_cases": total,
                        "diseases": diseases,
                        "disease_count": len(diseases)
                    }
                else:
                    complete_monthly[month_key] = {
                        "total_cases": 0,
                        "diseases": {},
                        "disease_count": 0
                    }
        
        return complete_monthly


async def test_service(zip_code: str = "10001", years: int = 5):
    """Test the outbreak data service for a single ZIP code"""
    print("=" * 60)
    print("ProGen Health - Outbreak Data Service Test")
    print("=" * 60)
    
    async with OutbreakDataService() as service:
        result = await service.get_outbreak_history(
            zip_code=zip_code,
            years=years,
            include_realtime=True
        )
        
        print("\n" + "=" * 60)
        print("RESULTS")
        print("=" * 60)
        
        print(f"\nZIP Code: {result['zip_code']}")
        print(f"County: {result.get('county', 'N/A')}")
        print(f"State: {result.get('state', 'N/A')}")
        print(f"Year Range: {result.get('year_range', 'N/A')}")
        
        print(f"\nSource Records: {result['total_source_records']}")
        print(f"ZIP-Level Records: {result['zip_level_records']}")
        
        print("\n--- Sources Status ---")
        for source, status in result.get("sources_status", {}).items():
            status_str = status.get("status", "unknown")
            records = status.get("records", 0)
            print(f"  {source}: {status_str} ({records} records)")
        
        summary = result.get("summary", {})
        print("\n--- Summary (ZIP-Level Estimates) ---")
        print(f"Diseases Tracked: {summary.get('diseases_tracked', 0)}")
        
        print("\nTop Diseases (ZIP-Level):")
        for item in summary.get("top_diseases", [])[:5]:
            cases = item.get('estimated_zip_cases', item.get('total_cases', 0))
            print(f"  - {item['disease']}: {cases:,} estimated cases")
        
        print("\nCases by Year (ZIP-Level):")
        for year, count in summary.get("cases_by_year", {}).items():
            print(f"  {year}: {count:,} cases")
        
        # Show state-level for comparison
        state_totals = summary.get("state_level_totals", {})
        if state_totals.get("top_diseases_state"):
            print("\nState-Level Comparison (top 3):")
            for item in state_totals.get("top_diseases_state", [])[:3]:
                print(f"  - {item['disease']}: {item['state_cases']:,} state cases")
        
        print("\n--- Sample Records ---")
        for record in result.get("records", [])[:5]:
            print(f"  {record['disease']} | {record['year']}/{record.get('month', 'N/A')} | "
                  f"{record['case_count']} cases | Source: {record['source']}")
        
        # Save full result to JSON
        output_file = os.path.join(os.path.dirname(__file__), f"outbreak_data_{zip_code}.json")
        with open(output_file, 'w') as f:
            json.dump(result, f, indent=2, default=str)
        print(f"\nFull results saved to: {output_file}")
        
        return result


if __name__ == "__main__":
    import sys
    
    zip_code = sys.argv[1] if len(sys.argv) > 1 else "10001"
    years = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    
    print(f"\n{'='*60}")
    print(f"OUTBREAK DATA SERVICE")
    print(f"ZIP Code: {zip_code}")
    print(f"Historical Years: {years}")
    print(f"{'='*60}")
    
    asyncio.run(test_service(zip_code, years))
