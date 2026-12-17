"""
Parse GridMET NetCDF bulk climate data and fill missing ZIP codes
GridMET is 4km resolution covering all of CONUS
"""
from pathlib import Path
import sqlite3
import numpy as np
from datetime import datetime
import os
import sys

try:
    import xarray as xr
except ImportError:
    print("Installing xarray...")
    os.system("pip install xarray netCDF4")
    import xarray as xr

DB_PATH = str(Path(__file__).resolve().parents[2] / "insurer-platform/progen_adherence.db")
CLIMATE_DIR = str(Path(__file__).resolve().parents[2] / "services/background-process/bulk_climate_data")

def get_missing_zips_with_coords():
    """Get ZIP codes missing climate data with their coordinates"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT g.postcode, g.lat, g.lon
        FROM zip_code_geometry g
        WHERE g.lat IS NOT NULL AND g.lon IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM climate_monthly_zip c WHERE c.zip_code = g.postcode)
    """)
    zips = cur.fetchall()
    conn.close()
    return zips

def extract_climate_for_location(lat, lon, year, tmax_ds, tmin_ds, pr_ds):
    """Extract climate data for a specific lat/lon from GridMET datasets"""
    try:
        # GridMET uses day index, extract monthly averages
        monthly_data = []
        
        for month in range(1, 13):
            # Filter to this month
            month_mask = tmax_ds['day'].dt.month == month
            
            # Get data for this location (nearest neighbor)
            tmax_vals = tmax_ds['air_temperature'].sel(lat=lat, lon=lon, method='nearest').where(month_mask, drop=True).values
            tmin_vals = tmin_ds['air_temperature'].sel(lat=lat, lon=lon, method='nearest').where(month_mask, drop=True).values
            pr_vals = pr_ds['precipitation_amount'].sel(lat=lat, lon=lon, method='nearest').where(month_mask, drop=True).values
            
            # Remove NaN values
            tmax_vals = tmax_vals[~np.isnan(tmax_vals)]
            tmin_vals = tmin_vals[~np.isnan(tmin_vals)]
            pr_vals = pr_vals[~np.isnan(pr_vals)]
            
            if len(tmax_vals) > 0 and len(tmin_vals) > 0:
                # GridMET temps are in Kelvin, convert to Celsius
                tmax_avg = np.mean(tmax_vals) - 273.15
                tmin_avg = np.mean(tmin_vals) - 273.15
                tavg = (tmax_avg + tmin_avg) / 2
                precip_total = np.sum(pr_vals) if len(pr_vals) > 0 else 0
                
                monthly_data.append({
                    'year': year,
                    'month': month,
                    'temperature_avg': round(tavg, 2),
                    'precipitation': round(precip_total, 2)
                })
        
        return monthly_data
    except Exception as e:
        return []

def main():
    print("=" * 70)
    print("  BULK CLIMATE DATA PARSER - GridMET NetCDF")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # Get missing ZIPs
    missing_zips = get_missing_zips_with_coords()
    print(f"\nMissing ZIPs to process: {len(missing_zips)}")
    
    if not missing_zips:
        print("No missing ZIPs!")
        return
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    total_records = 0
    years = [2020, 2021, 2022, 2023, 2024]
    
    for year in years:
        print(f"\n--- Processing Year {year} ---")
        
        # Load NetCDF files for this year
        tmax_file = os.path.join(CLIMATE_DIR, f"tmmx_{year}.nc")
        tmin_file = os.path.join(CLIMATE_DIR, f"tmmn_{year}.nc")
        pr_file = os.path.join(CLIMATE_DIR, f"pr_{year}.nc")
        
        if not all(os.path.exists(f) for f in [tmax_file, tmin_file, pr_file]):
            print(f"Missing files for {year}, skipping...")
            continue
        
        print(f"Loading NetCDF files for {year}...")
        tmax_ds = xr.open_dataset(tmax_file)
        tmin_ds = xr.open_dataset(tmin_file)
        pr_ds = xr.open_dataset(pr_file)
        
        # Get GridMET coordinate bounds
        lat_min, lat_max = float(tmax_ds.lat.min()), float(tmax_ds.lat.max())
        lon_min, lon_max = float(tmax_ds.lon.min()), float(tmax_ds.lon.max())
        print(f"GridMET coverage: Lat {lat_min:.1f} to {lat_max:.1f}, Lon {lon_min:.1f} to {lon_max:.1f}")
        
        year_records = 0
        for i, (zip_code, lat, lon) in enumerate(missing_zips):
            if i % 100 == 0:
                sys.stdout.write(f"\r  Processing ZIP {i+1}/{len(missing_zips)}...")
                sys.stdout.flush()
            
            # Check if ZIP is within GridMET bounds (CONUS only)
            if not (lat_min <= lat <= lat_max and lon_min <= lon <= lon_max):
                continue
            
            # Extract monthly data
            monthly_data = extract_climate_for_location(lat, lon, year, tmax_ds, tmin_ds, pr_ds)
            
            for record in monthly_data:
                cur.execute("""
                    INSERT OR IGNORE INTO climate_monthly_zip 
                    (zip_code, year, month, temperature_avg, precipitation)
                    VALUES (?, ?, ?, ?, ?)
                """, (zip_code, record['year'], record['month'], 
                      record['temperature_avg'], record['precipitation']))
                year_records += 1
        
        conn.commit()
        total_records += year_records
        print(f"\n  Year {year}: {year_records} records inserted")
        
        # Close datasets to free memory
        tmax_ds.close()
        tmin_ds.close()
        pr_ds.close()
    
    # Final stats
    cur.execute("SELECT COUNT(DISTINCT zip_code) FROM climate_monthly_zip")
    covered = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT postcode) FROM zip_code_geometry")
    total = cur.fetchone()[0]
    
    print("\n" + "=" * 70)
    print(f"  COMPLETE!")
    print(f"  Climate coverage: {covered}/{total} ZIPs ({covered/total*100:.1f}%)")
    print(f"  Total records added: {total_records}")
    print(f"  Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    conn.close()

if __name__ == "__main__":
    main()
