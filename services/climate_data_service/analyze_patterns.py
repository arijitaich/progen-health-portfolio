"""
Analyze climate patterns and correlations with health data
"""
import json
import os
from typing import Dict, List, Optional
from collections import defaultdict


def load_climate_data(zip_code: str) -> Optional[dict]:
    """Load climate data from a JSON file"""
    filename = f"climate_data_{zip_code}.json"
    if os.path.exists(filename):
        with open(filename, 'r') as f:
            return json.load(f)
    return None


def analyze_seasonal_patterns(zip_code: str):
    """Analyze seasonal climate patterns for a ZIP code"""
    data = load_climate_data(zip_code)
    
    if not data:
        print(f"No climate data found for ZIP {zip_code}")
        return
    
    records = data.get("records", [])
    summary = data.get("summary", {})
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"SEASONAL CLIMATE ANALYSIS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    # Seasonal groupings
    seasons = {
        "Winter (Dec-Feb)": [12, 1, 2],
        "Spring (Mar-May)": [3, 4, 5],
        "Summer (Jun-Aug)": [6, 7, 8],
        "Fall (Sep-Nov)": [9, 10, 11]
    }
    
    for season_name, months in seasons.items():
        season_records = [r for r in records if r.get("month") in months]
        
        if season_records:
            temps = [r.get("avg_temp") for r in season_records if r.get("avg_temp")]
            precip = [r.get("total_precipitation") for r in season_records if r.get("total_precipitation")]
            hdd = [r.get("heating_degree_days") for r in season_records if r.get("heating_degree_days")]
            cdd = [r.get("cooling_degree_days") for r in season_records if r.get("cooling_degree_days")]
            
            avg_temp = sum(temps) / len(temps) if temps else None
            avg_precip = sum(precip) / len(precip) if precip else None
            total_hdd = sum(hdd) if hdd else None
            total_cdd = sum(cdd) if cdd else None
            
            print(f"\n{season_name}:")
            print(f"  Average Temperature: {avg_temp:.1f}°F" if avg_temp else "  Average Temperature: N/A")
            print(f"  Average Precipitation: {avg_precip:.2f} inches" if avg_precip else "  Average Precipitation: N/A")
            if total_hdd:
                print(f"  Avg Heating Degree Days: {total_hdd/len(hdd):.0f}")
            if total_cdd:
                print(f"  Avg Cooling Degree Days: {total_cdd/len(cdd):.0f}")


def analyze_extreme_events(zip_code: str):
    """Identify extreme weather events in the climate data"""
    data = load_climate_data(zip_code)
    
    if not data:
        print(f"No climate data found for ZIP {zip_code}")
        return
    
    records = data.get("records", [])
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"EXTREME WEATHER EVENTS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    # Find extreme months
    if records:
        # Hottest month
        hottest = max((r for r in records if r.get("max_temp")), key=lambda x: x.get("max_temp", 0), default=None)
        if hottest:
            print(f"\n🔥 Hottest Month: {hottest.get('month')}/{hottest.get('year')}")
            print(f"   Max Temperature: {hottest.get('max_temp')}°F")
        
        # Coldest month
        coldest = min((r for r in records if r.get("min_temp")), key=lambda x: x.get("min_temp", 999), default=None)
        if coldest:
            print(f"\n❄️ Coldest Month: {coldest.get('month')}/{coldest.get('year')}")
            print(f"   Min Temperature: {coldest.get('min_temp')}°F")
        
        # Wettest month
        wettest = max((r for r in records if r.get("total_precipitation")), key=lambda x: x.get("total_precipitation", 0), default=None)
        if wettest:
            print(f"\n🌧️ Wettest Month: {wettest.get('month')}/{wettest.get('year')}")
            print(f"   Precipitation: {wettest.get('total_precipitation')} inches")
        
        # Snowiest month
        snowiest = max((r for r in records if r.get("snow_depth")), key=lambda x: x.get("snow_depth", 0), default=None)
        if snowiest and snowiest.get("snow_depth", 0) > 0:
            print(f"\n🌨️ Snowiest Month: {snowiest.get('month')}/{snowiest.get('year')}")
            print(f"   Snow: {snowiest.get('snow_depth')} inches")


def healthcare_climate_insights(zip_code: str):
    """Generate healthcare-relevant climate insights"""
    data = load_climate_data(zip_code)
    
    if not data:
        print(f"No climate data found for ZIP {zip_code}")
        return
    
    records = data.get("records", [])
    summary = data.get("summary", {})
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"HEALTHCARE CLIMATE INSIGHTS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    # Analyze heating/cooling needs (energy costs for patients)
    annual_hdd = []
    annual_cdd = []
    
    by_year = defaultdict(list)
    for r in records:
        by_year[r.get("year")].append(r)
    
    for year, year_records in by_year.items():
        hdd = sum(r.get("heating_degree_days", 0) for r in year_records if r.get("heating_degree_days"))
        cdd = sum(r.get("cooling_degree_days", 0) for r in year_records if r.get("cooling_degree_days"))
        if hdd > 0:
            annual_hdd.append(hdd)
        if cdd > 0:
            annual_cdd.append(cdd)
    
    if annual_hdd:
        avg_hdd = sum(annual_hdd) / len(annual_hdd)
        print(f"\n🏠 Energy Needs:")
        print(f"   Avg Annual Heating Degree Days: {avg_hdd:.0f}")
        
        # Categorize heating needs
        if avg_hdd > 6000:
            print(f"   ⚠️ HIGH heating needs - monitor patients for cold-related issues")
        elif avg_hdd > 4000:
            print(f"   Moderate heating needs")
        else:
            print(f"   Low heating needs")
    
    if annual_cdd:
        avg_cdd = sum(annual_cdd) / len(annual_cdd)
        print(f"   Avg Annual Cooling Degree Days: {avg_cdd:.0f}")
        
        if avg_cdd > 2000:
            print(f"   ⚠️ HIGH cooling needs - monitor patients for heat-related issues")
        elif avg_cdd > 1000:
            print(f"   Moderate cooling needs")
        else:
            print(f"   Low cooling needs")
    
    # Seasonal health risk periods
    monthly_normals = summary.get("monthly_normals", {})
    
    print(f"\n📅 Seasonal Health Risk Periods:")
    
    # Winter respiratory risk
    winter_months = ["Dec", "Jan", "Feb"]
    winter_temps = [monthly_normals.get(m, {}).get("avg_temp") for m in winter_months if m in monthly_normals]
    if winter_temps:
        avg_winter = sum(t for t in winter_temps if t) / len([t for t in winter_temps if t])
        if avg_winter < 32:
            print(f"   ❄️ COLD winters (avg {avg_winter:.1f}°F) - High respiratory infection risk")
        elif avg_winter < 45:
            print(f"   ❄️ Cool winters (avg {avg_winter:.1f}°F) - Moderate respiratory risk")
    
    # Summer heat risk
    summer_months = ["Jun", "Jul", "Aug"]
    summer_temps = [monthly_normals.get(m, {}).get("avg_temp") for m in summer_months if m in monthly_normals]
    if summer_temps:
        avg_summer = sum(t for t in summer_temps if t) / len([t for t in summer_temps if t])
        if avg_summer > 80:
            print(f"   🔥 HOT summers (avg {avg_summer:.1f}°F) - High heat illness risk")
        elif avg_summer > 70:
            print(f"   ☀️ Warm summers (avg {avg_summer:.1f}°F) - Monitor vulnerable patients")
    
    # Climate trends
    trends = summary.get("climate_trends", {})
    temp_trend = trends.get("temperature_trend_per_decade")
    
    if temp_trend:
        print(f"\n📈 Climate Trend Alert:")
        if temp_trend > 0.5:
            print(f"   ⚠️ Warming trend: +{temp_trend}°F/decade")
            print(f"   Consider: Increased heat illness risk, longer allergy seasons")
        elif temp_trend < -0.5:
            print(f"   Cooling trend: {temp_trend}°F/decade")


if __name__ == "__main__":
    import sys
    
    zip_code = sys.argv[1] if len(sys.argv) > 1 else "10001"
    
    analyze_seasonal_patterns(zip_code)
    analyze_extreme_events(zip_code)
    healthcare_climate_insights(zip_code)
