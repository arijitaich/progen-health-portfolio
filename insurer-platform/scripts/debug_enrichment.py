"""
Debug script to check what happened during enrichment
"""
import asyncio
import httpx
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'backend'))

CENSUS_API_KEY = os.getenv("CENSUS_API_KEY")

async def test_county_lookup(zip_code: str):
    """Test FCC county lookup"""
    print(f"\n🔍 Testing county lookup for ZIP {zip_code}")
    print("-" * 60)
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            url = f"https://geo.fcc.gov/api/census/area?lat=&lon=&format=json&censusYear=2020&showall=false&zip={zip_code}"
            print(f"URL: {url}")
            
            resp = await client.get(url)
            print(f"Status: {resp.status_code}")
            
            if resp.status_code == 200:
                data = resp.json()
                print(f"Response: {data}")
                
                results = data.get("results", [])
                if results:
                    first = results[0]
                    county_info = {
                        "state_fips": first.get("state_fips"),
                        "county_fips": first.get("county_fips"),
                        "state_name": first.get("state_name"),
                        "county_name": first.get("county_name")
                    }
                    print(f"✓ County Info: {county_info}")
                    return county_info
                else:
                    print("✗ No results in response")
            else:
                print(f"✗ HTTP Error: {resp.status_code}")
                print(f"Response: {resp.text}")
    except Exception as e:
        print(f"✗ Exception: {e}")
    
    return None

async def test_sahie_data(state_fips: str, county_fips: str):
    """Test SAHIE data fetch"""
    print(f"\n🔍 Testing SAHIE for State {state_fips}, County {county_fips}")
    print("-" * 60)
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            sahie_url = "https://api.census.gov/data/timeseries/healthins/sahie"
            params = {
                "get": "NAME,NIC_PT,NUI_PT,PCTIC_PT,PCTUI_PT",
                "for": f"county:{county_fips}",
                "in": f"state:{state_fips}",
                "YEAR": "2022",
                "AGECAT": "0",
                "IPRCAT": "0",
                "key": CENSUS_API_KEY
            }
            
            print(f"URL: {sahie_url}")
            print(f"Params: {params}")
            
            resp = await client.get(sahie_url, params=params)
            print(f"Status: {resp.status_code}")
            print(f"Response: {resp.text[:500]}")
            
            if resp.status_code == 200:
                arr = resp.json()
                if len(arr) >= 2:
                    print("✓ SAHIE data available")
                    return True
    except Exception as e:
        print(f"✗ Exception: {e}")
    
    return False

async def main():
    print("=" * 60)
    print("🔬 CENSUS DATA ENRICHMENT DEBUG")
    print("=" * 60)
    
    # Test with a few sample ZIP codes
    test_zips = ["90210", "10001", "60601", "33139"]
    
    for zip_code in test_zips:
        county_info = await test_county_lookup(zip_code)
        
        if county_info and county_info["state_fips"] and county_info["county_fips"]:
            await test_sahie_data(county_info["state_fips"], county_info["county_fips"])
        
        print()

if __name__ == "__main__":
    asyncio.run(main())
