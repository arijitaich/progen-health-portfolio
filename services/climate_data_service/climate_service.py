"""
ProGen Health - Climate Data Integration Service
Fetches month-by-month climate/weather data for the last 20 years for a ZIP code.

Data Sources:
- NOAA Climate Data Online (CDO) API - Primary source for historical data
- Open-Meteo Historical Weather API - Free alternative, no API key required
- Visual Crossing Weather API - Backup source

Maps data to ZIP code level using ZIP centroid coordinates.
"""

import asyncio
import aiohttp
import sqlite3
import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict
import calendar

# Database path for ZIP coordinate lookup
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CENSUS_DB_PATH = os.path.join(BASE_DIR, "insurer-platform", "progen_adherence.db")

# NOAA API Key (free registration at https://www.ncdc.noaa.gov/cdo-web/token)
# Get your own key at: https://www.ncdc.noaa.gov/cdo-web/token
NOAA_API_KEY = os.environ.get("NOAA_API_KEY", "")


@dataclass
class ClimateRecord:
    """Represents a single month's climate data"""
    zip_code: str
    year: int
    month: int
    
    # Temperature (Fahrenheit)
    avg_temp: Optional[float]
    max_temp: Optional[float]
    min_temp: Optional[float]
    
    # Precipitation (inches)
    total_precipitation: Optional[float]
    precipitation_days: Optional[int]
    
    # Additional metrics
    avg_humidity: Optional[float]  # Percentage
    avg_wind_speed: Optional[float]  # mph
    snow_depth: Optional[float]  # inches (if applicable)
    heating_degree_days: Optional[float]  # HDD
    cooling_degree_days: Optional[float]  # CDD
    
    # Metadata
    source: str
    latitude: Optional[float]
    longitude: Optional[float]
    location_name: Optional[str]
    data_quality: str  # 'complete', 'partial', 'estimated'


class ClimateDataService:
    """
    Integrates climate data sources to provide historical
    month-by-month weather data for any US ZIP code.
    """
    
    # NOAA Climate Data Online API
    NOAA_CDO_API = "https://www.ncdc.noaa.gov/cdo-web/api/v2"
    
    # Open-Meteo Historical Weather API (free, no key required)
    OPEN_METEO_API = "https://archive-api.open-meteo.com/v1/archive"
    
    # Visual Crossing Weather API (free tier available)
    VISUAL_CROSSING_API = "https://weather.visualcrossing.com/VisualCrossingWebServices/rest/services/timeline"
    
    # US ZIP code centroid coordinates (will be loaded from database)
    ZIP_COORDINATES_CACHE: Dict[str, Tuple[float, float]] = {}
    
    def __init__(self, noaa_api_key: str = None):
        self.session: Optional[aiohttp.ClientSession] = None
        self.noaa_api_key = noaa_api_key or NOAA_API_KEY
        self.zip_info_cache: Dict[str, Dict] = {}
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=120),
            headers={"User-Agent": "ProGenHealth-ClimateService/1.0"}
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    def get_zip_coordinates(self, zip_code: str) -> Optional[Dict]:
        """Get coordinates and location info for a ZIP code from local database"""
        if zip_code in self.zip_info_cache:
            return self.zip_info_cache[zip_code]
        
        try:
            conn = sqlite3.connect(CENSUS_DB_PATH)
            cursor = conn.cursor()
            
            # Try to get coordinates from zip_code_geometry table
            cursor.execute("""
                SELECT postcode, lat, lon
                FROM zip_code_geometry
                WHERE postcode = ?
            """, (zip_code,))
            
            geo_row = cursor.fetchone()
            
            # Also get county/state info from zip_county_mapping
            cursor.execute("""
                SELECT zip_code, county_name, state_name
                FROM zip_county_mapping
                WHERE zip_code = ?
            """, (zip_code,))
            
            county_row = cursor.fetchone()
            conn.close()
            
            if geo_row:
                result = {
                    "zip_code": geo_row[0],
                    "latitude": geo_row[1],
                    "longitude": geo_row[2],
                    "city": county_row[1] if county_row else "Unknown",
                    "state": county_row[2] if county_row else "Unknown"
                }
                self.zip_info_cache[zip_code] = result
                return result
            elif county_row:
                # Use approximate coordinates based on known ZIP patterns
                result = {
                    "zip_code": county_row[0],
                    "latitude": self._estimate_lat_from_zip(zip_code),
                    "longitude": self._estimate_lon_from_zip(zip_code),
                    "city": county_row[1],
                    "state": county_row[2]
                }
                self.zip_info_cache[zip_code] = result
                return result
                
        except Exception as e:
            print(f"[ClimateService] Error getting coordinates for ZIP {zip_code}: {e}")
        
        return None
    
    def _estimate_lat_from_zip(self, zip_code: str) -> float:
        """Rough latitude estimate based on ZIP code prefix"""
        # US ZIP codes roughly correspond to geographic regions
        prefix = int(zip_code[:3])
        
        # Very rough approximation based on ZIP prefix ranges
        if prefix < 100:  # Northeast
            return 41.0
        elif prefix < 300:  # East Coast
            return 38.0
        elif prefix < 400:  # Southeast
            return 33.0
        elif prefix < 500:  # Midwest
            return 42.0
        elif prefix < 600:  # Central
            return 40.0
        elif prefix < 700:  # South Central
            return 32.0
        elif prefix < 800:  # Mountain
            return 38.0
        elif prefix < 900:  # West
            return 37.0
        else:  # Pacific
            return 34.0
    
    def _estimate_lon_from_zip(self, zip_code: str) -> float:
        """Rough longitude estimate based on ZIP code prefix"""
        prefix = int(zip_code[:3])
        
        if prefix < 100:
            return -73.0
        elif prefix < 300:
            return -77.0
        elif prefix < 400:
            return -84.0
        elif prefix < 500:
            return -87.0
        elif prefix < 600:
            return -93.0
        elif prefix < 700:
            return -96.0
        elif prefix < 800:
            return -105.0
        elif prefix < 900:
            return -112.0
        else:
            return -118.0
    
    async def fetch_open_meteo_data(self, latitude: float, longitude: float,
                                     start_year: int, end_year: int) -> List[ClimateRecord]:
        """
        Fetch historical weather data from Open-Meteo Archive API
        Free, no API key required, global coverage
        Data available from 1940-present
        """
        records = []
        
        try:
            # Open-Meteo has a limit on date range, so we fetch year by year
            for year in range(start_year, end_year + 1):
                start_date = f"{year}-01-01"
                end_date = f"{year}-12-31"
                
                params = {
                    "latitude": latitude,
                    "longitude": longitude,
                    "start_date": start_date,
                    "end_date": end_date,
                    "daily": ",".join([
                        "temperature_2m_max",
                        "temperature_2m_min",
                        "temperature_2m_mean",
                        "precipitation_sum",
                        "rain_sum",
                        "snowfall_sum",
                        "precipitation_hours",
                        "windspeed_10m_max",
                        "relative_humidity_2m_mean"
                    ]),
                    "temperature_unit": "fahrenheit",
                    "windspeed_unit": "mph",
                    "precipitation_unit": "inch",
                    "timezone": "America/New_York"
                }
                
                async with self.session.get(self.OPEN_METEO_API, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        daily = data.get("daily", {})
                        
                        if daily and daily.get("time"):
                            # Aggregate daily data to monthly
                            monthly_data = self._aggregate_to_monthly(daily, year)
                            
                            for month, month_data in monthly_data.items():
                                record = ClimateRecord(
                                    zip_code="",  # Will be set by caller
                                    year=year,
                                    month=month,
                                    avg_temp=month_data.get("avg_temp"),
                                    max_temp=month_data.get("max_temp"),
                                    min_temp=month_data.get("min_temp"),
                                    total_precipitation=month_data.get("total_precipitation"),
                                    precipitation_days=month_data.get("precipitation_days"),
                                    avg_humidity=month_data.get("avg_humidity"),
                                    avg_wind_speed=month_data.get("avg_wind_speed"),
                                    snow_depth=month_data.get("snow_depth"),
                                    heating_degree_days=month_data.get("hdd"),
                                    cooling_degree_days=month_data.get("cdd"),
                                    source="Open-Meteo",
                                    latitude=latitude,
                                    longitude=longitude,
                                    location_name=None,
                                    data_quality="complete" if month_data.get("days_count", 0) >= 28 else "partial"
                                )
                                records.append(record)
                        
                        print(f"[ClimateService]   Open-Meteo {year}: {len(monthly_data)} months")
                    else:
                        print(f"[ClimateService]   Open-Meteo {year}: HTTP {response.status}")
                
                # Small delay between requests to be respectful
                await asyncio.sleep(0.3)
                
        except Exception as e:
            print(f"[ClimateService] Open-Meteo fetch error: {e}")
            import traceback
            traceback.print_exc()
        
        return records
    
    def _aggregate_to_monthly(self, daily_data: Dict, year: int) -> Dict[int, Dict]:
        """Aggregate daily weather data to monthly summaries"""
        monthly = defaultdict(lambda: {
            "temps": [], "max_temps": [], "min_temps": [],
            "precip": [], "humidity": [], "wind": [],
            "snow": [], "days_count": 0
        })
        
        times = daily_data.get("time", [])
        temp_mean = daily_data.get("temperature_2m_mean", [])
        temp_max = daily_data.get("temperature_2m_max", [])
        temp_min = daily_data.get("temperature_2m_min", [])
        precip = daily_data.get("precipitation_sum", [])
        humidity = daily_data.get("relative_humidity_2m_mean", [])
        wind = daily_data.get("windspeed_10m_max", [])
        snow = daily_data.get("snowfall_sum", [])
        
        for i, date_str in enumerate(times):
            try:
                month = int(date_str.split("-")[1])
                
                if i < len(temp_mean) and temp_mean[i] is not None:
                    monthly[month]["temps"].append(temp_mean[i])
                if i < len(temp_max) and temp_max[i] is not None:
                    monthly[month]["max_temps"].append(temp_max[i])
                if i < len(temp_min) and temp_min[i] is not None:
                    monthly[month]["min_temps"].append(temp_min[i])
                if i < len(precip) and precip[i] is not None:
                    monthly[month]["precip"].append(precip[i])
                if i < len(humidity) and humidity[i] is not None:
                    monthly[month]["humidity"].append(humidity[i])
                if i < len(wind) and wind[i] is not None:
                    monthly[month]["wind"].append(wind[i])
                if i < len(snow) and snow[i] is not None:
                    monthly[month]["snow"].append(snow[i])
                    
                monthly[month]["days_count"] += 1
                
            except (ValueError, IndexError):
                continue
        
        # Calculate monthly aggregates
        result = {}
        for month, data in monthly.items():
            avg_temp = sum(data["temps"]) / len(data["temps"]) if data["temps"] else None
            
            # Calculate heating/cooling degree days (base 65°F)
            hdd = sum(max(0, 65 - t) for t in data["temps"]) if data["temps"] else None
            cdd = sum(max(0, t - 65) for t in data["temps"]) if data["temps"] else None
            
            result[month] = {
                "avg_temp": round(avg_temp, 1) if avg_temp else None,
                "max_temp": round(max(data["max_temps"]), 1) if data["max_temps"] else None,
                "min_temp": round(min(data["min_temps"]), 1) if data["min_temps"] else None,
                "total_precipitation": round(sum(data["precip"]), 2) if data["precip"] else None,
                "precipitation_days": sum(1 for p in data["precip"] if p and p > 0.01),
                "avg_humidity": round(sum(data["humidity"]) / len(data["humidity"]), 1) if data["humidity"] else None,
                "avg_wind_speed": round(sum(data["wind"]) / len(data["wind"]), 1) if data["wind"] else None,
                "snow_depth": round(sum(data["snow"]), 1) if data["snow"] else None,
                "hdd": round(hdd, 0) if hdd else None,
                "cdd": round(cdd, 0) if cdd else None,
                "days_count": data["days_count"]
            }
        
        return result
    
    async def fetch_noaa_data(self, latitude: float, longitude: float,
                               start_year: int, end_year: int,
                               zip_code: str = None) -> List[ClimateRecord]:
        """
        Fetch historical climate data from NOAA Climate Data Online API
        Requires API key (free registration)
        More accurate station-based data
        """
        if not self.noaa_api_key:
            print("[ClimateService] NOAA API key not configured, skipping NOAA source")
            return []
        
        records = []
        headers = {"token": self.noaa_api_key}
        
        try:
            # First, find the nearest weather station
            station_url = f"{self.NOAA_CDO_API}/stations"
            params = {
                "extent": f"{latitude-0.5},{longitude-0.5},{latitude+0.5},{longitude+0.5}",
                "datatypeid": "TAVG,TMAX,TMIN,PRCP",
                "limit": 10
            }
            
            async with self.session.get(station_url, headers=headers, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    stations = data.get("results", [])
                    
                    if stations:
                        station_id = stations[0].get("id")
                        print(f"[ClimateService]   NOAA: Using station {station_id}")
                        
                        # Fetch monthly data for each year
                        for year in range(start_year, end_year + 1):
                            data_url = f"{self.NOAA_CDO_API}/data"
                            params = {
                                "datasetid": "GHCNDMS",  # Global Historical Climatology Network Monthly Summaries
                                "stationid": station_id,
                                "startdate": f"{year}-01-01",
                                "enddate": f"{year}-12-31",
                                "datatypeid": "TAVG,TMAX,TMIN,PRCP,SNOW,HTDD,CLDD",
                                "units": "standard",  # Fahrenheit, inches
                                "limit": 1000
                            }
                            
                            async with self.session.get(data_url, headers=headers, params=params) as data_response:
                                if data_response.status == 200:
                                    result = await data_response.json()
                                    # Process NOAA monthly data
                                    monthly_data = self._process_noaa_monthly(result.get("results", []), year)
                                    
                                    for month, month_data in monthly_data.items():
                                        record = ClimateRecord(
                                            zip_code=zip_code or "",
                                            year=year,
                                            month=month,
                                            avg_temp=month_data.get("TAVG"),
                                            max_temp=month_data.get("TMAX"),
                                            min_temp=month_data.get("TMIN"),
                                            total_precipitation=month_data.get("PRCP"),
                                            precipitation_days=None,
                                            avg_humidity=None,
                                            avg_wind_speed=None,
                                            snow_depth=month_data.get("SNOW"),
                                            heating_degree_days=month_data.get("HTDD"),
                                            cooling_degree_days=month_data.get("CLDD"),
                                            source="NOAA CDO",
                                            latitude=latitude,
                                            longitude=longitude,
                                            location_name=stations[0].get("name"),
                                            data_quality="complete"
                                        )
                                        records.append(record)
                                
                                await asyncio.sleep(0.5)  # NOAA rate limit
                else:
                    print(f"[ClimateService]   NOAA stations lookup failed: HTTP {response.status}")
                    
        except Exception as e:
            print(f"[ClimateService] NOAA fetch error: {e}")
        
        return records
    
    def _process_noaa_monthly(self, results: List[Dict], year: int) -> Dict[int, Dict]:
        """Process NOAA monthly data results"""
        monthly = defaultdict(dict)
        
        for item in results:
            try:
                date_str = item.get("date", "")[:10]
                month = int(date_str.split("-")[1])
                datatype = item.get("datatype")
                value = item.get("value")
                
                if datatype and value is not None:
                    # NOAA returns temperatures in tenths of degrees
                    if datatype in ["TAVG", "TMAX", "TMIN"]:
                        value = value / 10.0
                    # Precipitation in tenths of inches
                    elif datatype == "PRCP":
                        value = value / 10.0
                    
                    monthly[month][datatype] = round(value, 1)
            except (ValueError, IndexError):
                continue
        
        return monthly
    
    async def get_climate_history(self, zip_code: str, years: int = 20,
                                   use_noaa: bool = True,
                                   use_open_meteo: bool = True) -> Dict[str, Any]:
        """
        Get month-by-month climate data for a ZIP code for the specified number of years.
        
        Args:
            zip_code: US ZIP code
            years: Number of years of historical data (default: 20)
            use_noaa: Whether to try NOAA API (requires API key)
            use_open_meteo: Whether to use Open-Meteo (free, no key)
        
        Returns:
            Dictionary with climate records and summary statistics
        """
        print(f"\n[ClimateService] Fetching {years}-year climate history for ZIP {zip_code}")
        
        # Get coordinates for ZIP code
        zip_info = self.get_zip_coordinates(zip_code)
        
        if not zip_info:
            print(f"[ClimateService] Warning: Could not find coordinates for ZIP {zip_code}, using estimates")
            zip_info = {
                "zip_code": zip_code,
                "latitude": self._estimate_lat_from_zip(zip_code),
                "longitude": self._estimate_lon_from_zip(zip_code),
                "city": "Unknown",
                "state": "Unknown"
            }
        
        latitude = zip_info.get("latitude")
        longitude = zip_info.get("longitude")
        
        print(f"[ClimateService] Location: {zip_info.get('city')}, {zip_info.get('state')}")
        print(f"[ClimateService] Coordinates: {latitude}, {longitude}")
        
        current_year = datetime.now().year
        start_year = current_year - years
        end_year = current_year - 1  # Don't include incomplete current year
        
        all_records: List[ClimateRecord] = []
        sources_status = {}
        
        # Fetch from Open-Meteo (primary, free source)
        if use_open_meteo:
            print(f"\n[ClimateService] Fetching from Open-Meteo ({start_year}-{end_year})...")
            try:
                open_meteo_records = await self.fetch_open_meteo_data(
                    latitude, longitude, start_year, end_year
                )
                for r in open_meteo_records:
                    r.zip_code = zip_code
                all_records.extend(open_meteo_records)
                sources_status["Open-Meteo"] = {
                    "status": "success",
                    "records": len(open_meteo_records)
                }
            except Exception as e:
                sources_status["Open-Meteo"] = {"status": "error", "error": str(e)}
        
        # Fetch from NOAA if API key is available
        if use_noaa and self.noaa_api_key:
            print(f"\n[ClimateService] Fetching from NOAA CDO ({start_year}-{end_year})...")
            try:
                noaa_records = await self.fetch_noaa_data(
                    latitude, longitude, start_year, end_year, zip_code
                )
                all_records.extend(noaa_records)
                sources_status["NOAA CDO"] = {
                    "status": "success",
                    "records": len(noaa_records)
                }
            except Exception as e:
                sources_status["NOAA CDO"] = {"status": "error", "error": str(e)}
        elif use_noaa:
            sources_status["NOAA CDO"] = {"status": "skipped", "reason": "No API key"}
        
        # Remove duplicates (prefer NOAA over Open-Meteo when both available)
        records_dict = {}
        for record in all_records:
            key = (record.year, record.month)
            if key not in records_dict or record.source == "NOAA CDO":
                records_dict[key] = record
        
        final_records = sorted(records_dict.values(), key=lambda r: (r.year, r.month))
        
        # Generate summary statistics
        summary = self._generate_summary(final_records)
        
        result = {
            "zip_code": zip_code,
            "location": {
                "city": zip_info.get("city"),
                "state": zip_info.get("state"),
                "latitude": latitude,
                "longitude": longitude
            },
            "period": {
                "start_year": start_year,
                "end_year": end_year,
                "total_months": len(final_records)
            },
            "sources_status": sources_status,
            "records": [asdict(r) for r in final_records],
            "summary": summary
        }
        
        print(f"\n[ClimateService] Complete: {len(final_records)} monthly records")
        
        return result
    
    def _generate_summary(self, records: List[ClimateRecord]) -> Dict[str, Any]:
        """Generate summary statistics from climate records"""
        if not records:
            return {}
        
        # Organize by month for seasonal analysis
        by_month = defaultdict(list)
        by_year = defaultdict(list)
        
        for r in records:
            by_month[r.month].append(r)
            by_year[r.year].append(r)
        
        # Calculate monthly averages (climatological normals)
        monthly_normals = {}
        for month in range(1, 13):
            month_records = by_month[month]
            if month_records:
                temps = [r.avg_temp for r in month_records if r.avg_temp is not None]
                precip = [r.total_precipitation for r in month_records if r.total_precipitation is not None]
                
                monthly_normals[calendar.month_abbr[month]] = {
                    "avg_temp": round(sum(temps) / len(temps), 1) if temps else None,
                    "avg_precipitation": round(sum(precip) / len(precip), 2) if precip else None,
                    "record_high": round(max(r.max_temp for r in month_records if r.max_temp), 1) if any(r.max_temp for r in month_records) else None,
                    "record_low": round(min(r.min_temp for r in month_records if r.min_temp), 1) if any(r.min_temp for r in month_records) else None
                }
        
        # Calculate annual totals
        annual_stats = {}
        for year, year_records in by_year.items():
            temps = [r.avg_temp for r in year_records if r.avg_temp is not None]
            precip = [r.total_precipitation for r in year_records if r.total_precipitation is not None]
            hdd = [r.heating_degree_days for r in year_records if r.heating_degree_days is not None]
            cdd = [r.cooling_degree_days for r in year_records if r.cooling_degree_days is not None]
            
            annual_stats[year] = {
                "avg_temp": round(sum(temps) / len(temps), 1) if temps else None,
                "total_precipitation": round(sum(precip), 1) if precip else None,
                "total_hdd": round(sum(hdd), 0) if hdd else None,
                "total_cdd": round(sum(cdd), 0) if cdd else None
            }
        
        # Overall statistics
        all_temps = [r.avg_temp for r in records if r.avg_temp is not None]
        all_precip = [r.total_precipitation for r in records if r.total_precipitation is not None]
        
        return {
            "overall": {
                "avg_annual_temp": round(sum(all_temps) / len(all_temps), 1) if all_temps else None,
                "avg_annual_precipitation": round(sum(all_precip) / len(all_precip) * 12, 1) if all_precip else None,
                "hottest_month_on_record": max(records, key=lambda r: r.max_temp or 0).__dict__ if records else None,
                "coldest_month_on_record": min(records, key=lambda r: r.min_temp or 999).__dict__ if records else None,
                "wettest_month_on_record": max(records, key=lambda r: r.total_precipitation or 0).__dict__ if records else None
            },
            "monthly_normals": monthly_normals,
            "annual_stats": annual_stats,
            "climate_trends": self._calculate_trends(annual_stats)
        }
    
    def _calculate_trends(self, annual_stats: Dict[int, Dict]) -> Dict[str, Any]:
        """Calculate climate trends over the period"""
        if len(annual_stats) < 5:
            return {"note": "Insufficient data for trend analysis"}
        
        years = sorted(annual_stats.keys())
        temps = [annual_stats[y]["avg_temp"] for y in years if annual_stats[y]["avg_temp"]]
        precip = [annual_stats[y]["total_precipitation"] for y in years if annual_stats[y]["total_precipitation"]]
        
        # Simple linear trend
        def calc_trend(values):
            if len(values) < 2:
                return None
            n = len(values)
            x_mean = (n - 1) / 2
            y_mean = sum(values) / n
            
            numerator = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
            denominator = sum((i - x_mean) ** 2 for i in range(n))
            
            if denominator == 0:
                return None
            
            slope = numerator / denominator
            return round(slope * 10, 2)  # Per decade
        
        temp_trend = calc_trend(temps)
        precip_trend = calc_trend(precip)
        
        return {
            "temperature_trend_per_decade": temp_trend,
            "temperature_trend_description": self._describe_trend(temp_trend, "°F"),
            "precipitation_trend_per_decade": precip_trend,
            "precipitation_trend_description": self._describe_trend(precip_trend, "inches")
        }
    
    def _describe_trend(self, trend: Optional[float], unit: str) -> str:
        """Generate human-readable trend description"""
        if trend is None:
            return "Insufficient data"
        
        if abs(trend) < 0.1:
            return "Stable (no significant change)"
        elif trend > 0:
            return f"Increasing by approximately {abs(trend)} {unit} per decade"
        else:
            return f"Decreasing by approximately {abs(trend)} {unit} per decade"


async def main():
    """Test the climate data service"""
    import sys
    
    # Default ZIP code for testing
    zip_code = "10001"  # New York, NY
    years = 20
    
    if len(sys.argv) > 1:
        zip_code = sys.argv[1]
    if len(sys.argv) > 2:
        years = int(sys.argv[2])
    
    print(f"="*60)
    print(f"ProGen Health - Climate Data Service")
    print(f"Fetching {years}-year climate history for ZIP {zip_code}")
    print(f"="*60)
    
    async with ClimateDataService() as service:
        result = await service.get_climate_history(zip_code, years=years)
        
        # Save results to file
        output_file = f"climate_data_{zip_code}.json"
        with open(output_file, "w") as f:
            json.dump(result, f, indent=2, default=str)
        
        print(f"\n{'='*60}")
        print(f"Results saved to: {output_file}")
        print(f"{'='*60}")
        
        # Print summary
        if result.get("summary"):
            summary = result["summary"]
            print(f"\n📊 CLIMATE SUMMARY FOR ZIP {zip_code}")
            print(f"-"*40)
            
            if summary.get("overall"):
                overall = summary["overall"]
                print(f"Average Annual Temperature: {overall.get('avg_annual_temp')}°F")
                print(f"Average Annual Precipitation: {overall.get('avg_annual_precipitation')} inches")
            
            if summary.get("climate_trends"):
                trends = summary["climate_trends"]
                print(f"\n📈 TRENDS:")
                print(f"Temperature: {trends.get('temperature_trend_description')}")
                print(f"Precipitation: {trends.get('precipitation_trend_description')}")
            
            if summary.get("monthly_normals"):
                print(f"\n🌡️ MONTHLY NORMALS:")
                for month, data in summary["monthly_normals"].items():
                    temp = data.get("avg_temp", "N/A")
                    precip = data.get("avg_precipitation", "N/A")
                    print(f"  {month}: {temp}°F, {precip}\" precip")


if __name__ == "__main__":
    asyncio.run(main())
