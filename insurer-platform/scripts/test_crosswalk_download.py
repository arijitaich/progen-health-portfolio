"""
Test Census ZCTA-County file download and parsing
"""
import httpx
import csv
import io
import asyncio

async def test_download():
    url = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt"
    
    async with httpx.AsyncClient(timeout=120) as client:
        print(f"Downloading from: {url}\n")
        resp = await client.get(url)
        
        print(f"Status: {resp.status_code}")
        print(f"Content length: {len(resp.text):,} chars\n")
        
        # Show first 1000 chars
        print("First 1000 characters:")
        print(resp.text[:1000])
        print("\n" + "=" * 60 + "\n")
        
        # Try parsing with different delimiters
        for delimiter in ['\t', '|', ',']:
            try:
                reader = csv.DictReader(io.StringIO(resp.text), delimiter=delimiter)
                rows = list(reader)
                print(f"Delimiter '{delimiter}': {len(rows)} rows")
                if rows:
                    print(f"  First row keys: {list(rows[0].keys())[:5]}")
                    print(f"  First row values: {list(rows[0].values())[:5]}")
            except Exception as e:
                print(f"Delimiter '{delimiter}': Error - {e}")
            print()

asyncio.run(test_download())
