"""
Test Census ZCTA-County file - find rows with actual ZIP codes
"""
import httpx
import csv
import io
import asyncio

async def test_download():
    url = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt"
    
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.get(url)
        
        reader = csv.DictReader(io.StringIO(resp.text), delimiter='|')
        
        count = 0
        has_zip = 0
        
        for row in reader:
            count += 1
            zip_code = row.get('GEOID_ZCTA5_20', '').strip()
            
            if zip_code and count <= 10:  # Show first 10 with ZIP codes
                print(f"ZIP: {zip_code}")
                state_county = row.get('GEOID_COUNTY_20', '').strip()
                if state_county and len(state_county) == 5:
                    state_fips = state_county[:2]
                    county_fips = state_county[2:]
                    print(f"  State FIPS: {state_fips}")
                    print(f"  County FIPS: {county_fips}")
                    print(f"  County Name: {row.get('NAMELSAD_COUNTY_20', '').strip()}")
                print()
            
            if zip_code:
                has_zip += 1
        
        print(f"\nTotal rows: {count:,}")
        print(f"Rows with ZIP codes: {has_zip:,}")

asyncio.run(test_download())
