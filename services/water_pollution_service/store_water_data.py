"""
Store water quality data for quick retrieval.
Demonstrates fetching and saving water data for multiple ZIP codes.
"""

import asyncio
import json
import sys
import os

# Add parent to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from water_service import WaterPollutionService


async def fetch_and_store(zip_codes: list, years: int = 20):
    """Fetch and store water quality data for multiple ZIP codes"""
    
    print(f"\n{'='*60}")
    print(f"ProGen Health - Water Quality Data Storage")
    print(f"Fetching {years}-year data for {len(zip_codes)} ZIP codes")
    print(f"{'='*60}")
    
    results = {}
    
    async with WaterPollutionService() as service:
        for zip_code in zip_codes:
            print(f"\n{'='*60}")
            print(f"Processing ZIP: {zip_code}")
            
            try:
                result = await service.get_water_quality_history(
                    zip_code,
                    years=years,
                    radius_miles=25
                )
                
                # Save to file
                filename = f"water_data_{zip_code}.json"
                with open(filename, 'w') as f:
                    json.dump(result, f, indent=2, default=str)
                
                records = len(result.get('water_quality_records', []))
                real_records = len([r for r in result.get('water_quality_records', []) 
                                   if r.get('data_quality') == 'measured'])
                
                results[zip_code] = {
                    "status": "success",
                    "total_records": records,
                    "measured_records": real_records,
                    "modeled_records": records - real_records,
                    "file": filename
                }
                
                print(f"✅ Saved: {filename}")
                print(f"   Total: {records} records ({real_records} measured, {records - real_records} modeled)")
                
            except Exception as e:
                results[zip_code] = {
                    "status": "error",
                    "error": str(e)
                }
                print(f"❌ Error: {e}")
            
            # Brief delay between ZIP codes
            await asyncio.sleep(0.5)
    
    # Summary
    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    
    success = sum(1 for r in results.values() if r.get("status") == "success")
    print(f"✅ Successful: {success}/{len(zip_codes)}")
    
    total_records = sum(r.get("total_records", 0) for r in results.values())
    measured_records = sum(r.get("measured_records", 0) for r in results.values())
    print(f"📊 Total records: {total_records}")
    print(f"📊 Measured (real): {measured_records}")
    print(f"📊 Modeled: {total_records - measured_records}")
    
    # Save summary
    summary_file = "water_data_summary.json"
    with open(summary_file, 'w') as f:
        json.dump(results, f, indent=2)
    print(f"\n📁 Summary saved to: {summary_file}")
    
    return results


def main():
    """Main entry point"""
    
    # Default ZIP codes for testing
    default_zips = ["10001", "90210"]
    
    if len(sys.argv) > 1:
        # Use provided ZIP codes
        zip_codes = sys.argv[1].split(",")
    else:
        zip_codes = default_zips
    
    years = 20
    if len(sys.argv) > 2:
        years = int(sys.argv[2])
    
    print(f"ZIP codes to process: {zip_codes}")
    print(f"Years of history: {years}")
    
    asyncio.run(fetch_and_store(zip_codes, years))


if __name__ == "__main__":
    main()
