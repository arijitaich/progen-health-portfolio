"""
Climate Data Fetcher Module
Fetches climate data from Open-Meteo Historical Weather API
Stores monthly aggregated data in the database
"""

import asyncio
import aiohttp
import sqlite3
from datetime import datetime, date
from dataclasses import dataclass
from typing import List, Dict, Set, Tuple, Optional
import logging
import calendar

from db_schema import get_connection, get_zip_coordinates, get_existing_months

logger = logging.getLogger(__name__)


@dataclass
class ClimateMonthlyRecord:
    zip_code: str
    year: int
    month: int
    avg_temp_c: float = None
    min_temp_c: float = None
    max_temp_c: float = None
    temp_std_dev: float = None
    total_precipitation_mm: float = None
    max_daily_precip_mm: float = None
    rain_days: int = None
    avg_relative_humidity: float = None
    min_relative_humidity: float = None
    max_relative_humidity: float = None
    avg_wind_speed_kmh: float = None
    max_wind_gust_kmh: float = None
    heat_wave_days: int = None
    cold_snap_days: int = None
    heavy_rain_events: int = None
    high_wind_events: int = None
    avg_uv_index: float = None
    max_uv_index: float = None
    sunshine_hours: float = None
    avg_pressure_hpa: float = None
    data_source: str = "Open-Meteo"
    data_quality: str = "good"


class ClimateFetcher:
    """Fetches and stores climate data from Open-Meteo API"""
    
    BASE_URL = "https://archive-api.open-meteo.com/v1/archive"
    
    def __init__(self):
        self.session = None
        self.records_fetched = 0
        self.records_inserted = 0
        self.errors = []
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=60),
            connector=aiohttp.TCPConnector(limit=10)
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    def get_months_to_fetch(self, zip_code: str, start_year: int, end_year: int, end_month: int) -> List[Tuple[int, int]]:
        """Determine which months need to be fetched (not already in DB)"""
        existing = get_existing_months("climate", zip_code)
        
        months_needed = []
        for year in range(start_year, end_year + 1):
            max_month = end_month if year == end_year else 12
            for month in range(1, max_month + 1):
                if (year, month) not in existing:
                    months_needed.append((year, month))
        
        return months_needed
    
    async def fetch_year_data(self, lat: float, lon: float, year: int, max_retries: int = 3) -> Optional[Dict]:
        """Fetch a full year of daily climate data from Open-Meteo"""
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"
        
        # Don't fetch future dates
        today = date.today()
        if year > today.year:
            return None
        if year == today.year:
            end_date = today.strftime("%Y-%m-%d")
        
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": end_date,
            "daily": ",".join([
                "temperature_2m_mean",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "rain_sum",
                "relative_humidity_2m_mean",
                "relative_humidity_2m_max",
                "relative_humidity_2m_min",
                "wind_speed_10m_max",
                "wind_gusts_10m_max",
                "sunshine_duration",
                "uv_index_max",
                "surface_pressure_mean"
            ]),
            "timezone": "America/New_York"
        }
        
        for attempt in range(max_retries):
            try:
                async with self.session.get(self.BASE_URL, params=params) as response:
                    if response.status == 200:
                        return await response.json()
                    elif response.status == 429:
                        # Rate limited - wait and retry
                        wait_time = 2 ** attempt + 1  # Exponential backoff: 2, 3, 5 seconds
                        logger.debug(f"Rate limited for {year}, waiting {wait_time}s...")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        logger.warning(f"Open-Meteo API returned {response.status} for {year}")
                        return None
            except Exception as e:
                logger.error(f"Error fetching climate data for {year}: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(1)
                    continue
                return None
        
        return None
    
    def aggregate_to_monthly(self, data: Dict, year: int) -> Dict[int, Dict]:
        """Aggregate daily data to monthly records"""
        if not data or "daily" not in data:
            return {}
        
        daily = data["daily"]
        dates = daily.get("time", [])
        
        monthly_data = {}
        
        for i, date_str in enumerate(dates):
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            if dt.year != year:
                continue
            
            month = dt.month
            if month not in monthly_data:
                monthly_data[month] = {
                    "temps": [],
                    "temp_maxs": [],
                    "temp_mins": [],
                    "precips": [],
                    "rain_days": 0,
                    "humidity_means": [],
                    "humidity_maxs": [],
                    "humidity_mins": [],
                    "wind_speeds": [],
                    "wind_gusts": [],
                    "sunshine": [],
                    "uv_indices": [],
                    "pressures": [],
                    "heat_wave_days": 0,
                    "cold_snap_days": 0,
                    "heavy_rain_events": 0,
                    "high_wind_events": 0,
                }
            
            md = monthly_data[month]
            
            # Temperature
            temp = daily.get("temperature_2m_mean", [None])[i] if i < len(daily.get("temperature_2m_mean", [])) else None
            if temp is not None:
                md["temps"].append(temp)
                if temp >= 35:  # Heat wave: >= 35°C
                    md["heat_wave_days"] += 1
                if temp <= -10:  # Cold snap: <= -10°C
                    md["cold_snap_days"] += 1
            
            temp_max = daily.get("temperature_2m_max", [None])[i] if i < len(daily.get("temperature_2m_max", [])) else None
            if temp_max is not None:
                md["temp_maxs"].append(temp_max)
            
            temp_min = daily.get("temperature_2m_min", [None])[i] if i < len(daily.get("temperature_2m_min", [])) else None
            if temp_min is not None:
                md["temp_mins"].append(temp_min)
            
            # Precipitation
            precip = daily.get("precipitation_sum", [None])[i] if i < len(daily.get("precipitation_sum", [])) else None
            if precip is not None:
                md["precips"].append(precip)
                if precip > 0.1:  # Count as rain day if > 0.1mm
                    md["rain_days"] += 1
                if precip >= 25:  # Heavy rain: >= 25mm
                    md["heavy_rain_events"] += 1
            
            # Humidity
            hum_mean = daily.get("relative_humidity_2m_mean", [None])[i] if i < len(daily.get("relative_humidity_2m_mean", [])) else None
            if hum_mean is not None:
                md["humidity_means"].append(hum_mean)
            
            hum_max = daily.get("relative_humidity_2m_max", [None])[i] if i < len(daily.get("relative_humidity_2m_max", [])) else None
            if hum_max is not None:
                md["humidity_maxs"].append(hum_max)
            
            hum_min = daily.get("relative_humidity_2m_min", [None])[i] if i < len(daily.get("relative_humidity_2m_min", [])) else None
            if hum_min is not None:
                md["humidity_mins"].append(hum_min)
            
            # Wind
            wind = daily.get("wind_speed_10m_max", [None])[i] if i < len(daily.get("wind_speed_10m_max", [])) else None
            if wind is not None:
                md["wind_speeds"].append(wind)
                if wind >= 50:  # High wind: >= 50 km/h
                    md["high_wind_events"] += 1
            
            gust = daily.get("wind_gusts_10m_max", [None])[i] if i < len(daily.get("wind_gusts_10m_max", [])) else None
            if gust is not None:
                md["wind_gusts"].append(gust)
            
            # Sunshine (convert seconds to hours)
            sunshine = daily.get("sunshine_duration", [None])[i] if i < len(daily.get("sunshine_duration", [])) else None
            if sunshine is not None:
                md["sunshine"].append(sunshine / 3600)  # Convert to hours
            
            # UV Index
            uv = daily.get("uv_index_max", [None])[i] if i < len(daily.get("uv_index_max", [])) else None
            if uv is not None:
                md["uv_indices"].append(uv)
            
            # Pressure
            pressure = daily.get("surface_pressure_mean", [None])[i] if i < len(daily.get("surface_pressure_mean", [])) else None
            if pressure is not None:
                md["pressures"].append(pressure)
        
        return monthly_data
    
    def create_monthly_records(self, zip_code: str, year: int, monthly_data: Dict[int, Dict], months_needed: List[Tuple[int, int]]) -> List[ClimateMonthlyRecord]:
        """Create ClimateMonthlyRecord objects from aggregated data"""
        records = []
        months_needed_set = {m for y, m in months_needed if y == year}
        
        for month, md in monthly_data.items():
            if month not in months_needed_set:
                continue
            
            def safe_avg(lst):
                return round(sum(lst) / len(lst), 2) if lst else None
            
            def safe_max(lst):
                return round(max(lst), 2) if lst else None
            
            def safe_min(lst):
                return round(min(lst), 2) if lst else None
            
            def safe_sum(lst):
                return round(sum(lst), 2) if lst else None
            
            def safe_std(lst):
                if not lst or len(lst) < 2:
                    return None
                mean = sum(lst) / len(lst)
                variance = sum((x - mean) ** 2 for x in lst) / len(lst)
                return round(variance ** 0.5, 2)
            
            record = ClimateMonthlyRecord(
                zip_code=zip_code,
                year=year,
                month=month,
                avg_temp_c=safe_avg(md["temps"]),
                min_temp_c=safe_min(md["temp_mins"]) if md["temp_mins"] else safe_min(md["temps"]),
                max_temp_c=safe_max(md["temp_maxs"]) if md["temp_maxs"] else safe_max(md["temps"]),
                temp_std_dev=safe_std(md["temps"]),
                total_precipitation_mm=safe_sum(md["precips"]),
                max_daily_precip_mm=safe_max(md["precips"]),
                rain_days=md["rain_days"],
                avg_relative_humidity=safe_avg(md["humidity_means"]),
                min_relative_humidity=safe_min(md["humidity_mins"]) if md["humidity_mins"] else safe_min(md["humidity_means"]),
                max_relative_humidity=safe_max(md["humidity_maxs"]) if md["humidity_maxs"] else safe_max(md["humidity_means"]),
                avg_wind_speed_kmh=safe_avg(md["wind_speeds"]),
                max_wind_gust_kmh=safe_max(md["wind_gusts"]),
                heat_wave_days=md["heat_wave_days"],
                cold_snap_days=md["cold_snap_days"],
                heavy_rain_events=md["heavy_rain_events"],
                high_wind_events=md["high_wind_events"],
                avg_uv_index=safe_avg(md["uv_indices"]),
                max_uv_index=safe_max(md["uv_indices"]),
                sunshine_hours=safe_sum(md["sunshine"]),
                avg_pressure_hpa=safe_avg(md["pressures"]),
                data_source="Open-Meteo Historical",
                data_quality="measured"
            )
            records.append(record)
        
        return records
    
    def insert_records(self, records: List[ClimateMonthlyRecord]) -> int:
        """Insert records into database"""
        if not records:
            return 0
        
        conn = get_connection()
        cursor = conn.cursor()
        
        inserted = 0
        for record in records:
            try:
                cursor.execute("""
                    INSERT OR REPLACE INTO climate_monthly_data (
                        zip_code, year, month,
                        avg_temp_c, min_temp_c, max_temp_c, temp_std_dev,
                        total_precipitation_mm, max_daily_precip_mm, rain_days,
                        avg_relative_humidity, min_relative_humidity, max_relative_humidity,
                        avg_wind_speed_kmh, max_wind_gust_kmh,
                        heat_wave_days, cold_snap_days, heavy_rain_events, high_wind_events,
                        avg_uv_index, max_uv_index, sunshine_hours,
                        avg_pressure_hpa, data_source, data_quality,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, (
                    record.zip_code, record.year, record.month,
                    record.avg_temp_c, record.min_temp_c, record.max_temp_c, record.temp_std_dev,
                    record.total_precipitation_mm, record.max_daily_precip_mm, record.rain_days,
                    record.avg_relative_humidity, record.min_relative_humidity, record.max_relative_humidity,
                    record.avg_wind_speed_kmh, record.max_wind_gust_kmh,
                    record.heat_wave_days, record.cold_snap_days, record.heavy_rain_events, record.high_wind_events,
                    record.avg_uv_index, record.max_uv_index, record.sunshine_hours,
                    record.avg_pressure_hpa, record.data_source, record.data_quality
                ))
                inserted += 1
            except Exception as e:
                logger.error(f"Error inserting climate record: {e}")
        
        conn.commit()
        conn.close()
        return inserted
    
    async def fetch_zip_code(self, zip_code: str, start_year: int, end_year: int, end_month: int) -> Dict:
        """Fetch all missing climate data for a single ZIP code"""
        result = {
            "zip_code": zip_code,
            "months_needed": 0,
            "months_fetched": 0,
            "records_inserted": 0,
            "errors": []
        }
        
        # Get coordinates
        coords = get_zip_coordinates(zip_code)
        if not coords:
            result["errors"].append(f"No coordinates found for ZIP {zip_code}")
            return result
        
        lat, lon = coords["lat"], coords["lon"]
        
        # Get months that need fetching
        months_needed = self.get_months_to_fetch(zip_code, start_year, end_year, end_month)
        result["months_needed"] = len(months_needed)
        
        if not months_needed:
            logger.debug(f"ZIP {zip_code}: All months already in database")
            return result
        
        # Group by year for efficient API calls
        years_needed = sorted(set(y for y, m in months_needed))
        
        all_records = []
        for year in years_needed:
            # Add delay to respect rate limits (500ms between requests)
            await asyncio.sleep(0.5)
            
            data = await self.fetch_year_data(lat, lon, year)
            if data:
                monthly_data = self.aggregate_to_monthly(data, year)
                records = self.create_monthly_records(zip_code, year, monthly_data, months_needed)
                all_records.extend(records)
                result["months_fetched"] += len(records)
            else:
                result["errors"].append(f"Failed to fetch data for {year}")
        
        # Insert all records
        if all_records:
            inserted = self.insert_records(all_records)
            result["records_inserted"] = inserted
            self.records_inserted += inserted
        
        self.records_fetched += result["months_fetched"]
        
        return result


async def fetch_climate_for_zips(zip_codes: List[str], start_year: int = 2005, batch_size: int = 50) -> Dict:
    """
    Fetch climate data for multiple ZIP codes
    Only fetches months not already in database
    """
    today = date.today()
    end_year = today.year
    end_month = today.month
    
    logger.info(f"Climate Fetcher: Processing {len(zip_codes)} ZIP codes")
    logger.info(f"Date range: {start_year}-01 to {end_year}-{end_month:02d}")
    
    results = {
        "total_zips": len(zip_codes),
        "processed_zips": 0,
        "total_months_needed": 0,
        "total_months_fetched": 0,
        "total_records_inserted": 0,
        "errors": []
    }
    
    async with ClimateFetcher() as fetcher:
        for i in range(0, len(zip_codes), batch_size):
            batch = zip_codes[i:i + batch_size]
            batch_num = i // batch_size + 1
            total_batches = (len(zip_codes) + batch_size - 1) // batch_size
            
            logger.info(f"Processing batch {batch_num}/{total_batches} ({len(batch)} ZIPs)")
            
            for zip_code in batch:
                try:
                    zip_result = await fetcher.fetch_zip_code(zip_code, start_year, end_year, end_month)
                    results["processed_zips"] += 1
                    results["total_months_needed"] += zip_result["months_needed"]
                    results["total_months_fetched"] += zip_result["months_fetched"]
                    results["total_records_inserted"] += zip_result["records_inserted"]
                    
                    if zip_result["errors"]:
                        results["errors"].extend(zip_result["errors"])
                    
                    if zip_result["records_inserted"] > 0:
                        logger.info(f"  ZIP {zip_code}: Inserted {zip_result['records_inserted']} climate records")
                    
                except Exception as e:
                    logger.error(f"Error processing ZIP {zip_code}: {e}")
                    results["errors"].append(f"ZIP {zip_code}: {str(e)}")
            
            # Progress update
            progress = (results["processed_zips"] / results["total_zips"]) * 100
            logger.info(f"Progress: {results['processed_zips']}/{results['total_zips']} ({progress:.1f}%) - {results['total_records_inserted']} records inserted")
    
    return results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    # Test with a few ZIP codes
    test_zips = ["10001", "90210", "33139"]
    
    async def test():
        results = await fetch_climate_for_zips(test_zips, start_year=2020)
        print(f"\nResults: {results}")
    
    asyncio.run(test())
