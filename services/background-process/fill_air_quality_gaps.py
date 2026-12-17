"""
Air Quality Gap Filler - Downloads missing air quality data from Open-Meteo API
Note: Open-Meteo AQ data is available from ~2022 onwards (satellite-derived)
Run in background: python fill_air_quality_gaps.py

ERROR LOG: errors are written to fill_air_quality_gaps_errors.log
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
LOG_PATH = str(Path(__file__).resolve().parents[2] / "services/background-process/fill_air_quality_gaps_errors.log")
API = "https://air-quality-api.open-meteo.com/v1/air-quality"
BATCH_SIZE = 500
YEARS = range(2022, 2025)  # Open-Meteo AQ available from ~2022
MAX_RETRIES = 3
RETRY_DELAY = 5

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

def fetch_air_quality(lat, lon, zip_code):
    """Fetch air quality data from Open-Meteo with retry logic"""
    all_data = []
    errors_this_zip = 0
    
    for year in YEARS:
        for half in [1, 2]:
            if half == 1:
                start, end = f"{year}-01-01", f"{year}-06-30"
            else:
                start, end = f"{year}-07-01", f"{year}-12-31"
            
            url = f"{API}?latitude={lat}&longitude={lon}&hourly=pm2_5,pm10,ozone,nitrogen_dioxide&start_date={start}&end_date={end}"
            
            for attempt in range(MAX_RETRIES):
                try:
                    r = requests.get(url, timeout=30)
                    
                    # Check for rate limiting
                    if r.status_code == 429:
                        error_stats["rate_limit"] += 1
                        wait_time = int(r.headers.get("Retry-After", 60))
                        logger.warning(f"RATE LIMITED! Waiting {wait_time}s... (ZIP: {zip_code})")
                        time.sleep(wait_time)
                        continue
                    
                    if r.status_code == 200:
                        d = r.json().get("hourly", {})
                        if d:
                            times = d.get("time", [])
                            pm25 = d.get("pm2_5", [])
                            pm10 = d.get("pm10", [])
                            ozone = d.get("ozone", [])
                            no2 = d.get("nitrogen_dioxide", [])
                            
                            monthly = {}
                            for i, t in enumerate(times):
                                mk = t[:7]
                                if mk not in monthly:
                                    monthly[mk] = {"pm25": [], "pm10": [], "ozone": [], "no2": []}
                                if pm25[i]: monthly[mk]["pm25"].append(pm25[i])
                                if pm10[i]: monthly[mk]["pm10"].append(pm10[i])
                                if ozone[i]: monthly[mk]["ozone"].append(ozone[i])
                                if no2[i]: monthly[mk]["no2"].append(no2[i])
                            
                            for mk, v in monthly.items():
                                if v["pm25"]:
                                    # Calculate AQI from PM2.5 (simplified)
                                    pm25_avg = sum(v["pm25"]) / len(v["pm25"])
                                    if pm25_avg <= 12:
                                        aqi = int(pm25_avg * 50 / 12)
                                    elif pm25_avg <= 35.4:
                                        aqi = int(50 + (pm25_avg - 12) * 50 / 23.4)
                                    elif pm25_avg <= 55.4:
                                        aqi = int(100 + (pm25_avg - 35.4) * 50 / 20)
                                    else:
                                        aqi = int(150 + (pm25_avg - 55.4) * 50 / 25)
                                    
                                    all_data.append({
                                        "ym": mk,
                                        "pm25_avg": round(pm25_avg, 2),
                                        "pm10_avg": round(sum(v["pm10"])/len(v["pm10"]), 2) if v["pm10"] else None,
                                        "ozone_avg": round(sum(v["ozone"])/len(v["ozone"]), 2) if v["ozone"] else None,
                                        "no2_avg": round(sum(v["no2"])/len(v["no2"]), 2) if v["no2"] else None,
                                        "aqi": aqi
                                    })
                        break  # Success
                    else:
                        error_stats[f"http_{r.status_code}"] += 1
                        logger.warning(f"HTTP {r.status_code} for ZIP {zip_code}")
                        
                except requests.exceptions.Timeout:
                    error_stats["timeout"] += 1
                    errors_this_zip += 1
                    logger.warning(f"TIMEOUT: ZIP {zip_code}, attempt {attempt+1}/{MAX_RETRIES}")
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(RETRY_DELAY * (attempt + 1))
                        
                except requests.exceptions.ConnectionError:
                    error_stats["connection_error"] += 1
                    errors_this_zip += 1
                    logger.warning(f"CONNECTION ERROR: ZIP {zip_code}, attempt {attempt+1}/{MAX_RETRIES}")
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(RETRY_DELAY * (attempt + 1))
                        
                except Exception as e:
                    error_stats["other"] += 1
                    errors_this_zip += 1
                    logger.error(f"ERROR: ZIP {zip_code}: {type(e).__name__}: {str(e)}")
                    break
                    
            time.sleep(0.03)
    
    if errors_this_zip > 3:
        failed_zips.append((zip_code, errors_this_zip))
        
    return all_data

def main():
    print("=" * 70)
    print("  AIR QUALITY GAP FILLER - Open-Meteo Satellite Data (2022-2024)")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Error log: {LOG_PATH}")
    print("=" * 70)
    
    logger.info("Air quality gap filler started")
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Count remaining gaps
    cur.execute("""
        SELECT COUNT(*) FROM zip_code_geometry g
        WHERE g.lat IS NOT NULL 
        AND NOT EXISTS (SELECT 1 FROM air_quality_monthly a WHERE a.zip_code = g.postcode)
    """)
    remaining = cur.fetchone()[0]
    print(f"\nRemaining ZIPs to process: {remaining}")
    print(f"Processing in batches of {BATCH_SIZE}")
    print(f"Estimated time: ~{remaining * 0.3:.0f} minutes\n")
    
    batch_num = 0
    total_records = 0
    
    while True:
        batch_num += 1
        cur.execute(f"""
            SELECT g.postcode, g.lat, g.lon FROM zip_code_geometry g
            WHERE g.lat IS NOT NULL 
            AND NOT EXISTS (SELECT 1 FROM air_quality_monthly a WHERE a.zip_code = g.postcode)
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
            
            data = fetch_air_quality(lat, lon, zc)
            for r in data:
                y, m = r["ym"].split("-")
                cur.execute("""
                    INSERT OR IGNORE INTO air_quality_monthly 
                    (zip_code, year, month, avg_aqi, pm25_avg, ozone_avg, no2_avg)
                    VALUES (?,?,?,?,?,?,?)
                """, (zc, int(y), int(m), r["aqi"], r["pm25_avg"], r["ozone_avg"], r["no2_avg"]))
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
    cur.execute("SELECT COUNT(DISTINCT zip_code) FROM air_quality_monthly")
    covered = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT postcode) FROM zip_code_geometry")
    total = cur.fetchone()[0]
    
    print("\n" + "=" * 70)
    print(f"  COMPLETE!")
    print(f"  Air Quality coverage: {covered}/{total} ZIPs ({covered/total*100:.1f}%)")
    print(f"  Total records added: {total_records}")
    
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
