"""
Store and analyze climate data results
"""
import json
import os


def store_climate_data(zip_code: str, data: dict):
    """Store climate data to a JSON file"""
    filename = f"climate_data_{zip_code}.json"
    with open(filename, 'w') as f:
        json.dump(data, f, indent=2, default=str)
    print(f"Climate data saved to {filename}")
    return filename


def load_climate_data(zip_code: str) -> dict:
    """Load climate data from a JSON file"""
    filename = f"climate_data_{zip_code}.json"
    if os.path.exists(filename):
        with open(filename, 'r') as f:
            return json.load(f)
    return None


def compare_climate(zip1: str, zip2: str):
    """Compare climate data between two ZIP codes"""
    data1 = load_climate_data(zip1)
    data2 = load_climate_data(zip2)
    
    if not data1 or not data2:
        print("Missing climate data for comparison")
        return
    
    print(f"\n{'='*60}")
    print(f"Climate Comparison: {zip1} vs {zip2}")
    print(f"{'='*60}")
    
    s1 = data1.get("summary", {}).get("overall", {})
    s2 = data2.get("summary", {}).get("overall", {})
    
    print(f"\n{'Metric':<30} {zip1:>12} {zip2:>12}")
    print(f"{'-'*54}")
    print(f"{'Avg Annual Temp (°F)':<30} {s1.get('avg_annual_temp', 'N/A'):>12} {s2.get('avg_annual_temp', 'N/A'):>12}")
    print(f"{'Avg Annual Precip (in)':<30} {s1.get('avg_annual_precipitation', 'N/A'):>12} {s2.get('avg_annual_precipitation', 'N/A'):>12}")
