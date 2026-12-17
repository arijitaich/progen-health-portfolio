"""
Test full Census Geocoder API response
"""
import httpx
import asyncio
import json

async def test_geocoder():
    # Test with ZIP 90210 (Beverly Hills, CA)
    # Lat: 34.0901, Lon: -118.4065
    
    url = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
    params = {
        "x": -118.4065,  # longitude
        "y": 34.0901,    # latitude
        "benchmark": "Public_AR_Current",
        "vintage": "Current_Current",
        "layers": "all",
        "format": "json"
    }
    
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        print(f"Testing Census Geocoder API...")
        
        resp = await client.get(url, params=params)
        
        if resp.status_code == 200:
            data = resp.json()
            result = data.get("result", {})
            geographies = result.get("geographies", {})
            
            # Print full Counties data
            counties = geographies.get("Counties", [])
            if counties:
                print("✓ County data:")
                print(json.dumps(counties[0], indent=2))
            
            # Print States data if available
            states = geographies.get("States", [])
            if states:
                print("\n✓ State data:")
                print(json.dumps(states[0], indent=2))

asyncio.run(test_geocoder())
