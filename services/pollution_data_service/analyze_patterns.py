"""
Analyze pollution patterns and health correlations
"""
import json
import os
from typing import Dict, List, Optional
from collections import defaultdict


def load_pollution_data(zip_code: str) -> Optional[dict]:
    """Load pollution data from a JSON file"""
    filename = f"pollution_data_{zip_code}.json"
    if os.path.exists(filename):
        with open(filename, 'r') as f:
            return json.load(f)
    return None


def analyze_air_quality_trends(zip_code: str):
    """Analyze air quality trends over time"""
    data = load_pollution_data(zip_code)
    
    if not data:
        print(f"No pollution data found for ZIP {zip_code}")
        return
    
    records = data.get("air_quality_records", [])
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"AIR QUALITY TREND ANALYSIS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    # Group by year
    by_year = defaultdict(list)
    for r in records:
        by_year[r.get("year")].append(r)
    
    years = sorted(by_year.keys())
    
    print(f"\n{'Year':<8} {'Avg PM2.5':<12} {'Avg Ozone':<12} {'Avg AQI':<10}")
    print(f"{'-'*42}")
    
    for year in years:
        year_records = by_year[year]
        pm25 = [r.get("pm25_avg") for r in year_records if r.get("pm25_avg")]
        ozone = [r.get("ozone_avg") for r in year_records if r.get("ozone_avg")]
        aqi = [r.get("aqi_avg") for r in year_records if r.get("aqi_avg")]
        
        avg_pm25 = sum(pm25) / len(pm25) if pm25 else None
        avg_ozone = sum(ozone) / len(ozone) if ozone else None
        avg_aqi = sum(aqi) / len(aqi) if aqi else None
        
        pm25_str = f"{avg_pm25:.1f} µg/m³" if avg_pm25 else "N/A"
        ozone_str = f"{avg_ozone:.1f} ppb" if avg_ozone else "N/A"
        aqi_str = f"{avg_aqi:.0f}" if avg_aqi else "N/A"
        
        print(f"{year:<8} {pm25_str:<12} {ozone_str:<12} {aqi_str:<10}")


def analyze_seasonal_pollution(zip_code: str):
    """Analyze seasonal pollution patterns"""
    data = load_pollution_data(zip_code)
    
    if not data:
        print(f"No pollution data found for ZIP {zip_code}")
        return
    
    records = data.get("air_quality_records", [])
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"SEASONAL POLLUTION PATTERNS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    # Group by season
    seasons = {
        "Winter (Dec-Feb)": [12, 1, 2],
        "Spring (Mar-May)": [3, 4, 5],
        "Summer (Jun-Aug)": [6, 7, 8],
        "Fall (Sep-Nov)": [9, 10, 11]
    }
    
    for season_name, months in seasons.items():
        season_records = [r for r in records if r.get("month") in months]
        
        if season_records:
            pm25 = [r.get("pm25_avg") for r in season_records if r.get("pm25_avg")]
            ozone = [r.get("ozone_avg") for r in season_records if r.get("ozone_avg")]
            aqi = [r.get("aqi_avg") for r in season_records if r.get("aqi_avg")]
            
            avg_pm25 = sum(pm25) / len(pm25) if pm25 else None
            avg_ozone = sum(ozone) / len(ozone) if ozone else None
            avg_aqi = sum(aqi) / len(aqi) if aqi else None
            
            print(f"\n{season_name}:")
            if avg_pm25:
                pm25_status = "⚠️ ELEVATED" if avg_pm25 > 12 else "✓ Normal"
                print(f"  PM2.5: {avg_pm25:.1f} µg/m³ {pm25_status}")
            if avg_ozone:
                ozone_status = "⚠️ ELEVATED" if avg_ozone > 70 else "✓ Normal"
                print(f"  Ozone: {avg_ozone:.1f} ppb {ozone_status}")
            if avg_aqi:
                aqi_status = "⚠️ UNHEALTHY" if avg_aqi > 100 else "✓ Healthy"
                print(f"  AQI: {avg_aqi:.0f} {aqi_status}")


def analyze_contamination_risk(zip_code: str):
    """Analyze contaminated site risks"""
    data = load_pollution_data(zip_code)
    
    if not data:
        print(f"No pollution data found for ZIP {zip_code}")
        return
    
    sites = data.get("contaminated_sites", [])
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"CONTAMINATION RISK ANALYSIS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    if not sites:
        print(f"\n✓ No contaminated sites found within search radius")
        return
    
    # Categorize by risk level
    high_risk = [s for s in sites if s.get("health_risk_level") == "high"]
    medium_risk = [s for s in sites if s.get("health_risk_level") == "medium"]
    low_risk = [s for s in sites if s.get("health_risk_level") == "low"]
    
    print(f"\n📊 SITE SUMMARY:")
    print(f"   Total Sites: {len(sites)}")
    print(f"   🔴 High Risk: {len(high_risk)}")
    print(f"   🟡 Medium Risk: {len(medium_risk)}")
    print(f"   🟢 Low Risk: {len(low_risk)}")
    
    if high_risk:
        print(f"\n⚠️ HIGH RISK SITES:")
        for site in high_risk[:5]:
            print(f"   • {site.get('site_name')}")
            print(f"     Distance: {site.get('distance_miles')} miles")
            print(f"     Type: {site.get('site_type')}")
            print(f"     Status: {site.get('status')}")
    
    # Calculate population exposure risk
    very_close = len([s for s in sites if s.get("distance_miles", 99) < 1])
    close = len([s for s in sites if 1 <= s.get("distance_miles", 99) < 3])
    moderate = len([s for s in sites if 3 <= s.get("distance_miles", 99) < 5])
    
    print(f"\n📏 PROXIMITY ANALYSIS:")
    print(f"   < 1 mile: {very_close} sites")
    print(f"   1-3 miles: {close} sites")
    print(f"   3-5 miles: {moderate} sites")


def healthcare_pollution_insights(zip_code: str):
    """Generate healthcare-relevant pollution insights"""
    data = load_pollution_data(zip_code)
    
    if not data:
        print(f"No pollution data found for ZIP {zip_code}")
        return
    
    records = data.get("air_quality_records", [])
    sites = data.get("contaminated_sites", [])
    summary = data.get("summary", {})
    location = data.get("location", {})
    
    print(f"\n{'='*60}")
    print(f"HEALTHCARE POLLUTION INSIGHTS")
    print(f"ZIP: {zip_code} - {location.get('city')}, {location.get('state')}")
    print(f"{'='*60}")
    
    # Air quality health impact
    aq = summary.get("air_quality", {})
    avg_pm25 = aq.get("avg_pm25")
    avg_aqi = aq.get("avg_aqi")
    
    print(f"\n🫁 RESPIRATORY HEALTH IMPACT:")
    
    if avg_pm25:
        if avg_pm25 > 35:
            print(f"   ⛔ CRITICAL: PM2.5 ({avg_pm25:.1f} µg/m³) exceeds unhealthy threshold")
            print(f"      → High asthma/COPD exacerbation risk")
            print(f"      → Recommend aggressive respiratory monitoring")
        elif avg_pm25 > 12:
            print(f"   ⚠️ ELEVATED: PM2.5 ({avg_pm25:.1f} µg/m³) above EPA standard")
            print(f"      → Moderate respiratory risk for sensitive patients")
            print(f"      → Consider air quality alerts for high-risk patients")
        elif avg_pm25 > 5:
            print(f"   ⚡ MODERATE: PM2.5 ({avg_pm25:.1f} µg/m³) above WHO guideline")
            print(f"      → Some increased risk for very sensitive individuals")
        else:
            print(f"   ✓ GOOD: PM2.5 ({avg_pm25:.1f} µg/m³) within healthy range")
    
    # Cardiovascular health
    print(f"\n❤️ CARDIOVASCULAR HEALTH IMPACT:")
    if avg_pm25 and avg_pm25 > 12:
        print(f"   ⚠️ Elevated PM2.5 associated with increased CVD risk")
        print(f"      → Monitor hypertensive and heart disease patients")
    else:
        print(f"   ✓ Air quality not significantly elevating CVD risk")
    
    # Cancer risk from contamination
    high_risk_sites = [s for s in sites if s.get("health_risk_level") == "high"]
    nearby_sites = [s for s in sites if s.get("distance_miles", 99) < 3]
    
    print(f"\n🎗️ CANCER/CONTAMINATION RISK:")
    if high_risk_sites:
        print(f"   ⚠️ {len(high_risk_sites)} high-risk contaminated sites nearby")
        print(f"      → Screen for environmental exposure history")
        print(f"      → Monitor for unexplained symptoms")
    elif nearby_sites:
        print(f"   ⚡ {len(nearby_sites)} contaminated sites within 3 miles")
        print(f"      → Awareness recommended for long-term residents")
    else:
        print(f"   ✓ No significant contamination sources identified")
    
    # Pediatric concerns
    print(f"\n👶 PEDIATRIC HEALTH CONCERNS:")
    if avg_pm25 and avg_pm25 > 10:
        print(f"   ⚠️ Children more susceptible to air pollution effects")
        print(f"      → Limit outdoor activity during poor air quality days")
        print(f"      → Consider indoor air filtration for daycare/schools")
    else:
        print(f"   ✓ Air quality acceptable for pediatric populations")
    
    # Prenatal concerns
    print(f"\n🤰 PRENATAL HEALTH CONCERNS:")
    if (avg_pm25 and avg_pm25 > 12) or high_risk_sites:
        print(f"   ⚠️ Environmental factors may affect fetal development")
        print(f"      → Recommend prenatal environmental exposure assessment")
        print(f"      → Consider air purification in home environment")
    else:
        print(f"   ✓ Environmental factors within acceptable range")
    
    # Health risk summary
    health_risk = summary.get("health_risk_assessment", {})
    risk_level = health_risk.get("risk_level", "unknown")
    
    print(f"\n{'='*60}")
    print(f"OVERALL ENVIRONMENTAL HEALTH RISK: {risk_level.upper()}")
    print(f"{'='*60}")
    
    if health_risk.get("recommendations"):
        print(f"\n📋 CLINICAL RECOMMENDATIONS:")
        for rec in health_risk.get("recommendations", []):
            print(f"   • {rec}")


if __name__ == "__main__":
    import sys
    
    zip_code = sys.argv[1] if len(sys.argv) > 1 else "10001"
    
    analyze_air_quality_trends(zip_code)
    analyze_seasonal_pollution(zip_code)
    analyze_contamination_risk(zip_code)
    healthcare_pollution_insights(zip_code)
