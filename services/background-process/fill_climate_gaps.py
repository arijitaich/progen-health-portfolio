"""
Climate Gap Filler - Downloads missing climate data from Open-Meteo API
Run in background: python fill_climate_gaps.py

ERROR LOG: errors are written to fill_climate_gaps_errors.log
"""
from pathlib import Path
import sqlite3
import requests
import time
import sys
import logging
from datetime import datetime
from collections import defaultdict

DB_PATH = str(Path(__file__).resolve().parents[2] / "insurer-platform/progen_adherence.db")
LOG_PATH = str(Path(__file__).resolve().parents[2] / "services/background-process/fill_climate_gaps_errors.log")
API = "https://archive-api.open-meteo.com/v1/archive"
BATCH_SIZE = 500
YEARS = range(2005, 2025)
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

# Error tracking
error_stats = defaultdict(int)
failed_zips = []

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_PATH),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def fetch_climate(lat, lon, zip_code):
    """Fetch 20 years of monthly climate data with retry logic"""
    all_data = []
    errors_this_zip = 0
    
    for year in YEARS:
        url = f"{API}?latitude={lat}&longitude={lon}&start_date={year}-01-01&end_date={year}-12-31&daily=temperature_2m_max,temperature_2m_min,precipitation_sum&timezone=auto"
        
        for attempt in range(MAX_RETRIES):
            try:
                r = requests.get(url, timeout=30)
                
                # Check for rate limiting
                if r.status_code == 429:
                    error_stats["rate_limit"] += 1
                    wait_time = int(r.headers.get("Retry-After", 60))
                    logger.warning(f"RATE LIMITED! Waiting {wait_time}s... (ZIP: {zip_code}, Year: {year})")
                    time.sleep(wait_time)
                    continue
                
                if r.status_code == 200:
                    d = r.json().get("daily", {})
                    if d:
                        dates = d.get("time", [])
                        tmax = d.get("temperature_2m_max", [])
                        tmin = d.get("temperature_2m_min", [])
                        precip = d.get("precipitation_sum", [])
                        monthly = {}
                        for i, dt in enumerate(dates):
                            mk = dt[:7]
                            if mk not in monthly:
                                monthly[mk] = {"tmax": [], "tmin": [], "precip": []}
                            if tmax[i]: monthly[mk]["tmax"].append(tmax[i])
                            if tmin[i]: monthly[mk]["tmin"].append(tmin[i])
                            if precip[i]: monthly[mk]["precip"].append(precip[i])
                        for mk, v in monthly.items():
                            if v["tmax"] and v["tmin"]:
                                tavg = (sum(v["tmax"])/len(v["tmax"]) + sum(v["tmin"])/len(v["tmin"])) / 2
                                all_data.append({
                                    "ym": mk,
                                    "tavg": round(tavg, 2),
                                    "precip": round(sum(v["precip"]), 2) if v["precip"] else 0
                                })
                    break  # Success, exit retry loop
                else:
                    error_stats[f"http_{r.status_code}"] += 1
                    logger.warning(f"HTTP {r.status_code} for ZIP {zip_code}, year {year}")
                    
            except requests.exceptions.Timeout:
                error_stats["timeout"] += 1
                errors_this_zip += 1
                logger.warning(f"TIMEOUT: ZIP {zip_code}, year {year}, attempt {attempt+1}/{MAX_RETRIES}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                    
            except requests.exceptions.ConnectionError:
                error_stats["connection_error"] += 1
                errors_this_zip += 1
                logger.warning(f"CONNECTION ERROR: ZIP {zip_code}, year {year}, attempt {attempt+1}/{MAX_RETRIES}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                    
            except Exception as e:
                error_stats["other"] += 1
                errors_this_zip += 1
                logger.error(f"ERROR: ZIP {zip_code}, year {year}: {type(e).__name__}: {str(e)}")
                break
                
        time.sleep(0.02)
    
    if errors_this_zip > 5:
        failed_zips.append((zip_code, errors_this_zip))
        
    return all_data

def main():
    print("=" * 70)
    print("  CLIMATE GAP FILLER - Open-Meteo Historical API")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Error log: {LOG_PATH}")
    print("=" * 70)
    
    logger.info("Climate gap filler started")
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Count remaining gaps
    cur.execute("""
        SELECT COUNT(*) FROM zip_code_geometry g
        WHERE g.lat IS NOT NULL 
        AND NOT EXISTS (SELECT 1 FROM climate_monthly_zip c WHERE c.zip_code = g.postcode)
    """)
    remaining = cur.fetchone()[0]
    print(f"\nRemaining ZIPs to process: {remaining}")
    print(f"Processing in batches of {BATCH_SIZE}")
    print(f"Estimated time: ~{remaining * 0.4:.0f} minutes\n")
    
    batch_num = 0
    total_records = 0
    
    while True:
        batch_num += 1
        cur.execute(f"""
            SELECT g.postcode, g.lat, g.lon FROM zip_code_geometry g
            WHERE g.lat IS NOT NULL 
            AND NOT EXISTS (SELECT 1 FROM climate_monthly_zip c WHERE c.zip_code = g.postcode)
            LIMIT {BATCH_SIZE}
        """)
        zips = cur.fetchall()
        
        if not zips:
            break
            
        print(f"\n--- Batch {batch_num}: {len(zips)} ZIPs ---")
        batch_start = time.time()
        batch_records = 0
        
        for i, (zc, lat, lon) in enumerate(zips):
            sys.stdout.write(f"\r  [{i+1}/{len(zips)}] {zc}...")
            sys.stdout.flush()
            
            data = fetch_climate(lat, lon, zc)
            for r in data:
                y, m = r["ym"].split("-")
                cur.execute(
                    "INSERT OR IGNORE INTO climate_monthly_zip (zip_code, year, month, temperature_avg, precipitation) VALUES (?,?,?,?,?)",
                    (zc, int(y), int(m), r["tavg"], r["precip"])
                )
            conn.commit()
            batch_records += len(data)
        
        elapsed = time.time() - batch_start
        total_records += batch_records
        
        # Show error stats after each batch
        if any(error_stats.values()):
            print(f"\n  Batch: {batch_records} records in {elapsed:.0f}s | Errors: {dict(error_stats)}")
        else:
            print(f"\n  Batch: {batch_records} records in {elapsed:.0f}s ({len(zips)/elapsed*60:.1f} ZIPs/min)")
        print(f"  Total: {total_records} records")
    
    # Final coverage check
    cur.execute("SELECT COUNT(DISTINCT zip_code) FROM climate_monthly_zip")
    covered = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT postcode) FROM zip_code_geometry")
    total = cur.fetchone()[0]
    
    print("\n" + "=" * 70)
    print(f"  COMPLETE!")
    print(f"  Climate coverage: {covered}/{total} ZIPs ({covered/total*100:.1f}%)")
    print(f"  Total records: {total_records}")
    
    # Final error summary
    if any(error_stats.values()):
        print(f"\n  ERROR SUMMARY:")
        for err_type, count in error_stats.items():
            print(f"    {err_type}: {count}")
        logger.info(f"Final error stats: {dict(error_stats)}")
    
    if failed_zips:
        print(f"\n  FAILED ZIPs ({len(failed_zips)}):")
        for zc, errs in failed_zips[:10]:
            print(f"    {zc}: {errs} errors")
        if len(failed_zips) > 10:
            print(f"    ... and {len(failed_zips) - 10} more (see log file)")
        logger.info(f"Failed ZIPs: {failed_zips}")
    
    print(f"\n  Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    conn.close()

if __name__ == "__main__":
    main()
