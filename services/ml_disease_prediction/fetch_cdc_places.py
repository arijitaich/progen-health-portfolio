"""
Fetch REAL CDC PLACES data for chronic disease prevalence.
This shows the ACTUAL ground truth data we should be training on.
"""

import requests
import json
from typing import Dict, List, Optional

CDC_PLACES_URL = "https://data.cdc.gov/resource/swc5-untb.json"

# Mapping of our chronic diseases to CDC PLACES measures
DISEASE_MEASURES = {
    "diabetes": "Diagnosed diabetes among adults",
    "heart_disease": "Coronary heart disease among adults", 
    "obesity": "Obesity among adults",
    "copd": "Chronic obstructive pulmonary disease among adults",
    "depression": "Depression among adults",
    "stroke": "Stroke among adults",
    "kidney_disease": "Chronic kidney disease among adults",
    "asthma": "Current asthma among adults",
    "cancer": "Cancer (excluding skin cancer) among adults",
    "hypertension": "High blood pressure among adults",
}


def fetch_county_prevalence(state: str, county: str) -> Dict[str, float]:
    """Fetch actual CDC prevalence rates for a county."""
    
    params = {
        "statedesc": state,
        "locationname": county,
        "$limit": 500
    }
    
    try:
        response = requests.get(CDC_PLACES_URL, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        prevalence = {}
        for record in data:
            measure = record.get("measure", "")
            value = record.get("data_value")
            data_type = record.get("datavaluetypeid", "")
            
            # Only get crude prevalence (not age-adjusted)
            if value and "crude" in data_type.lower():
                for disease, cdc_measure in DISEASE_MEASURES.items():
                    if cdc_measure.lower() in measure.lower():
                        try:
                            prevalence[disease] = float(value) / 100  # Convert to decimal
                        except:
                            pass
                            
        return prevalence
        
    except Exception as e:
        print(f"Error fetching CDC data: {e}")
        return {}


def fetch_all_counties(limit: int = 100) -> List[Dict]:
    """Fetch prevalence data for multiple counties for training."""
    
    params = {
        "category": "Health Outcomes",
        "$limit": limit * 20  # Multiple records per county
    }
    
    try:
        response = requests.get(CDC_PLACES_URL, params=params, timeout=60)
        response.raise_for_status()
        data = response.json()
        
        # Group by county
        counties = {}
        for record in data:
            key = f"{record.get('statedesc', '')}-{record.get('locationname', '')}"
            if key not in counties:
                counties[key] = {
                    "state": record.get("statedesc", ""),
                    "county": record.get("locationname", ""),
                    "geolocation": record.get("geolocation", {}),
                    "prevalence": {}
                }
            
            measure = record.get("measure", "")
            value = record.get("data_value")
            data_type = record.get("datavaluetypeid", "")
            
            if value and "crude" in data_type.lower():
                for disease, cdc_measure in DISEASE_MEASURES.items():
                    if cdc_measure.lower() in measure.lower():
                        try:
                            counties[key]["prevalence"][disease] = float(value) / 100
                        except:
                            pass
                            
        return list(counties.values())
        
    except Exception as e:
        print(f"Error: {e}")
        return []


def compare_predictions(zip_code: str, state: str, county: str):
    """Compare our predictions vs actual CDC data."""
    
    import sqlite3
    import os
    
    db_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "insurer-platform", "progen_adherence.db"
    )
    
    print("=" * 100)
    print(f"  COMPARISON: Our Predictions vs ACTUAL CDC PLACES Data")
    print(f"  Location: {county} County, {state}")
    print("=" * 100)
    
    # Get actual CDC data
    print("\n[1] Fetching REAL CDC PLACES data...")
    actual = fetch_county_prevalence(state, county)
    
    if not actual:
        print("    ⚠ Could not fetch CDC data for this county")
        print("    Let me try a broader search...")
        
        # Try getting any data
        params = {"$limit": 50, "category": "Health Outcomes", "statedesc": state}
        try:
            response = requests.get(CDC_PLACES_URL, params=params, timeout=30)
            data = response.json()
            print(f"\n    Found {len(data)} records for {state}:")
            
            seen = set()
            for r in data[:30]:
                measure = r.get("measure", "")
                value = r.get("data_value", "")
                location = r.get("locationname", "")
                if measure and value and measure not in seen:
                    print(f"      {location}: {measure} = {value}%")
                    seen.add(measure)
        except Exception as e:
            print(f"    Error: {e}")
        return
    
    print(f"    ✓ Retrieved data for {len(actual)} conditions")
    
    # Get our predictions from database
    print("\n[2] Retrieving our stored predictions...")
    our_predictions = {}
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT disease_type, prevalence_rate 
            FROM chronic_disease_estimates 
            WHERE zip_code = ?
        """, (zip_code,))
        
        for row in cursor.fetchall():
            our_predictions[row[0]] = row[1]
        
        conn.close()
        print(f"    ✓ Retrieved {len(our_predictions)} predictions from database")
    except Exception as e:
        print(f"    ⚠ Error reading database: {e}")
    
    # Compare
    print("\n" + "=" * 100)
    print("  SIDE-BY-SIDE COMPARISON")
    print("=" * 100)
    print(f"\n{'Disease':<20} {'Our Prediction':>15} {'CDC Actual':>15} {'Difference':>15} {'Accuracy':>12}")
    print("-" * 80)
    
    for disease in sorted(set(list(actual.keys()) + list(our_predictions.keys()))):
        ours = our_predictions.get(disease)
        theirs = actual.get(disease)
        
        ours_str = f"{ours*100:.1f}%" if ours else "N/A"
        theirs_str = f"{theirs*100:.1f}%" if theirs else "N/A"
        
        if ours and theirs:
            diff = (ours - theirs) * 100
            diff_str = f"{diff:+.1f}%"
            
            # Calculate accuracy (how close we are)
            error_pct = abs(ours - theirs) / theirs * 100
            if error_pct < 10:
                accuracy = "✓ GOOD"
            elif error_pct < 25:
                accuracy = "~ OK"
            else:
                accuracy = "✗ OFF"
        else:
            diff_str = "N/A"
            accuracy = "-"
            
        print(f"{disease:<20} {ours_str:>15} {theirs_str:>15} {diff_str:>15} {accuracy:>12}")
    
    print("\n" + "=" * 100)
    print("  VERDICT")
    print("=" * 100)
    
    if actual and our_predictions:
        total_error = 0
        count = 0
        for disease in actual:
            if disease in our_predictions:
                error = abs(our_predictions[disease] - actual[disease]) / actual[disease]
                total_error += error
                count += 1
        
        if count > 0:
            avg_error = (total_error / count) * 100
            print(f"\n  Average Error: {avg_error:.1f}%")
            
            if avg_error < 15:
                print("  Rating: ✓ PREDICTIONS ARE REASONABLY ACCURATE")
            elif avg_error < 30:
                print("  Rating: ~ PREDICTIONS NEED IMPROVEMENT")
            else:
                print("  Rating: ✗ PREDICTIONS ARE SIGNIFICANTLY OFF - NEED ML TRAINING")


def show_available_data():
    """Show what CDC PLACES data is available."""
    
    print("=" * 100)
    print("  CDC PLACES AVAILABLE DATA")
    print("=" * 100)
    
    params = {
        "$limit": 1000,
        "category": "Health Outcomes"
    }
    
    response = requests.get(CDC_PLACES_URL, params=params, timeout=30)
    data = response.json()
    
    # Unique measures
    measures = set()
    states = set()
    counties = set()
    
    for record in data:
        measures.add(record.get("measure", ""))
        states.add(record.get("statedesc", ""))
        counties.add(f"{record.get('statedesc')}: {record.get('locationname')}")
    
    print(f"\n  Total Records Sampled: {len(data)}")
    print(f"  Unique States: {len(states)}")
    print(f"  Unique Counties: {len(counties)}")
    print(f"  Unique Measures: {len(measures)}")
    
    print("\n  HEALTH MEASURES AVAILABLE:")
    print("-" * 50)
    for m in sorted(measures):
        if m:
            print(f"    • {m}")
    
    print("\n  SAMPLE COUNTIES:")
    print("-" * 50)
    for c in sorted(list(counties))[:20]:
        print(f"    • {c}")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        if sys.argv[1] == "--compare":
            # Compare for ZIP 10001 (New York County)
            compare_predictions("10001", "New York", "New York")
        elif sys.argv[1] == "--available":
            show_available_data()
        elif sys.argv[1] == "--county":
            state = sys.argv[2] if len(sys.argv) > 2 else "New York"
            county = sys.argv[3] if len(sys.argv) > 3 else "New York"
            data = fetch_county_prevalence(state, county)
            print(f"\nCDC PLACES data for {county}, {state}:")
            for disease, rate in data.items():
                print(f"  {disease}: {rate*100:.1f}%")
    else:
        print("Usage:")
        print("  python fetch_cdc_places.py --compare       # Compare our predictions vs CDC actual")
        print("  python fetch_cdc_places.py --available     # Show what data is available")
        print("  python fetch_cdc_places.py --county STATE COUNTY  # Get data for specific county")
        
        # Show quick sample
        print("\n" + "=" * 80)
        print("Quick Sample - Fetching 10 counties...")
        counties = fetch_all_counties(10)
        print(f"Retrieved data for {len(counties)} counties")
        
        for c in counties[:5]:
            if c["prevalence"]:
                print(f"\n{c['county']}, {c['state']}:")
                for disease, rate in list(c["prevalence"].items())[:5]:
                    print(f"  {disease}: {rate*100:.1f}%")
