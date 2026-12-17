"""
Test Census Geocoder API with a sample ZIP
"""
import httpx
import asyncio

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
        print(f"URL: {url}")
        print(f"Params: {params}\n")
        
        resp = await client.get(url, params=params)
        
        print(f"Status: {resp.status_code}")
        print(f"Response: {resp.text[:1000]}\n")
        
        if resp.status_code == 200:
            data = resp.json()
            result = data.get("result", {})
            geographies = result.get("geographies", {})
            counties = geographies.get("Counties", [])
            
            if counties:
                county = counties[0]
                print(f"✓ Found county!")
                print(f"State FIPS: {county.get('STATE')}")
                print(f"County FIPS: {county.get('COUNTY')}")
                print(f"State Name: {county.get('STATE_NAME')}")
                print(f"County Name: {county.get('NAME')}")

asyncio.run(test_geocoder())
