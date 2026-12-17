"""Search for all available CDC measures."""
import requests

url = "https://data.cdc.gov/resource/swc5-untb.json"

params = {
    "stateabbr": "NY",
    "locationname": "New York",
    "$limit": 500
}

response = requests.get(url, params=params, timeout=30)
data = response.json()

print("ALL CDC PLACES MEASURES FOR NEW YORK COUNTY (Manhattan):")
print("=" * 80)

seen = set()
for r in data:
    measure = r.get("measure", "")
    value = r.get("data_value", "")
    dtype = r.get("datavaluetypeid", "")
    
    if measure not in seen and value:
        seen.add(measure)
        marker = "✓" if "crude" in dtype.lower() else " "
        print(f"  {marker} {measure}: {value}%")

print(f"\nTotal unique measures: {len(seen)}")
