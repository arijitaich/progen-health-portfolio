"""
Store and manage pollution data results
"""
import json
import os


def store_pollution_data(zip_code: str, data: dict):
    """Store pollution data to a JSON file"""
    filename = f"pollution_data_{zip_code}.json"
    with open(filename, 'w') as f:
        json.dump(data, f, indent=2, default=str)
    print(f"Pollution data saved to {filename}")
    return filename


def load_pollution_data(zip_code: str) -> dict:
    """Load pollution data from a JSON file"""
    filename = f"pollution_data_{zip_code}.json"
    if os.path.exists(filename):
        with open(filename, 'r') as f:
            return json.load(f)
    return None


def compare_pollution(zip1: str, zip2: str):
    """Compare pollution data between two ZIP codes"""
    data1 = load_pollution_data(zip1)
    data2 = load_pollution_data(zip2)
    
    if not data1 or not data2:
        print("Missing pollution data for comparison")
        return
    
    print(f"\n{'='*70}")
    print(f"Pollution Comparison: {zip1} vs {zip2}")
    print(f"{'='*70}")
    
    s1 = data1.get("summary", {}).get("air_quality", {})
    s2 = data2.get("summary", {}).get("air_quality", {})
    
    site1 = data1.get("summary", {}).get("contaminated_sites", {})
    site2 = data2.get("summary", {}).get("contaminated_sites", {})
    
    print(f"\n{'Metric':<35} {zip1:>15} {zip2:>15}")
    print(f"{'-'*65}")
    print(f"{'Avg PM2.5 (µg/m³)':<35} {s1.get('avg_pm25', 'N/A'):>15} {s2.get('avg_pm25', 'N/A'):>15}")
    print(f"{'Avg Ozone (ppb)':<35} {s1.get('avg_ozone', 'N/A'):>15} {s2.get('avg_ozone', 'N/A'):>15}")
    print(f"{'Avg AQI':<35} {s1.get('avg_aqi', 'N/A'):>15} {s2.get('avg_aqi', 'N/A'):>15}")
    print(f"{'Contaminated Sites':<35} {site1.get('total_sites', 'N/A'):>15} {site2.get('total_sites', 'N/A'):>15}")
    print(f"{'High Risk Sites':<35} {site1.get('high_risk_sites', 'N/A'):>15} {site2.get('high_risk_sites', 'N/A'):>15}")
    
    # Risk comparison
    risk1 = data1.get("summary", {}).get("health_risk_assessment", {}).get("risk_level", "unknown")
    risk2 = data2.get("summary", {}).get("health_risk_assessment", {}).get("risk_level", "unknown")
    
    print(f"\n{'Health Risk Level':<35} {risk1.upper():>15} {risk2.upper():>15}")


def get_pollution_summary(zip_code: str) -> dict:
    """Get a quick pollution summary for a ZIP code"""
    data = load_pollution_data(zip_code)
    
    if not data:
        return {"error": f"No data for ZIP {zip_code}"}
    
    summary = data.get("summary", {})
    aq = summary.get("air_quality", {})
    sites = summary.get("contaminated_sites", {})
    risk = summary.get("health_risk_assessment", {})
    
    return {
        "zip_code": zip_code,
        "location": data.get("location", {}),
        "avg_pm25": aq.get("avg_pm25"),
        "avg_aqi": aq.get("avg_aqi"),
        "pm25_trend": aq.get("pm25_trend", {}).get("trend"),
        "contaminated_sites": sites.get("total_sites", 0),
        "high_risk_sites": sites.get("high_risk_sites", 0),
        "health_risk_level": risk.get("risk_level"),
        "risk_factors": risk.get("risk_factors", [])
    }
