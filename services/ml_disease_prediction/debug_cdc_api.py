"""Debug script to understand CDC PLACES API structure."""

import requests

url = "https://data.cdc.gov/resource/swc5-untb.json"

# Just get some records
params = {
    "category": "Health Outcomes",
    "$limit": 200
}

print("Fetching CDC PLACES data...")
response = requests.get(url, params=params, timeout=30)
data = response.json()

print(f"Got {len(data)} records")

if data:
    print("\nSample record keys:", list(data[0].keys()))
    print("\nSample record:")
    for k, v in data[0].items():
        print(f"  {k}: {v}")
    
    # Group by location
    print("\n" + "=" * 80)
    print("LOCATIONS IN DATA:")
    print("=" * 80)
    
    locations = {}
    for r in data:
        state = r.get("statedesc", "")
        county = r.get("locationname", "")
        measure = r.get("measure", "")
        value = r.get("data_value", "")
        dtype = r.get("datavaluetypeid", "")
        
        key = f"{state}|{county}"
        if key not in locations:
            locations[key] = {"diseases": {}}
        
        if "crude" in dtype.lower() and value:
            locations[key]["diseases"][measure] = value
    
    print(f"\nUnique locations: {len(locations)}")
    
    for loc, info in list(locations.items())[:10]:
        state, county = loc.split("|")
        print(f"\n{county}, {state}:")
        for disease, value in list(info["diseases"].items())[:8]:
            print(f"  {disease}: {value}%")
