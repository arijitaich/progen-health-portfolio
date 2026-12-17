"""
Parse EPA bulk air quality CSV data and fill missing ZIP codes
EPA provides daily AQI by county - we aggregate to monthly by ZIP
"""
from pathlib import Path
import sqlite3
import csv
import os
from datetime import datetime
from collections import defaultdict

DB_PATH = str(Path(__file__).resolve().parents[2] / "insurer-platform/progen_adherence.db")
AQ_DIR = str(Path(__file__).resolve().parents[2] / "services/background-process/bulk_air_quality")

def get_zip_county_mapping():
    """Get ZIP to county FIPS mapping"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT zip_code, state_fips, county_fips 
        FROM zip_county_mapping
    """)
    mapping = {}
    for zip_code, state_fips, county_fips in cur.fetchall():
        key = (state_fips, county_fips)
        if key not in mapping:
            mapping[key] = []
        mapping[key].append(zip_code)
    conn.close()
    return mapping

def get_existing_zip_coverage():
    """Get ZIPs that already have air quality data"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT zip_code FROM air_quality_monthly")
    existing = set(row[0] for row in cur.fetchall())
    conn.close()
    return existing

def parse_epa_csv(filepath):
    """Parse EPA daily AQI CSV and aggregate to monthly by county"""
    monthly_data = defaultdict(lambda: {'aqi': [], 'good': 0, 'moderate': 0, 'unhealthy_sens': 0, 
                                         'unhealthy': 0, 'very_unhealthy': 0, 'hazardous': 0,
                                         'pollutant': defaultdict(int)})
    
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            state_fips = row['State Code'].zfill(2)
            county_fips = row['County Code'].zfill(3)
            date = row['Date']
            year = int(date.split('-')[0])
            month = int(date.split('-')[1])
            aqi = int(row['AQI'])
            category = row['Category']
            pollutant = row['Defining Parameter']
            
            key = (state_fips, county_fips, year, month)
            monthly_data[key]['aqi'].append(aqi)
            monthly_data[key]['pollutant'][pollutant] += 1
            
            # Count days by category
            if category == 'Good':
                monthly_data[key]['good'] += 1
            elif category == 'Moderate':
                monthly_data[key]['moderate'] += 1
            elif 'Unhealthy for Sensitive' in category:
                monthly_data[key]['unhealthy_sens'] += 1
            elif category == 'Unhealthy':
                monthly_data[key]['unhealthy'] += 1
            elif category == 'Very Unhealthy':
                monthly_data[key]['very_unhealthy'] += 1
            elif category == 'Hazardous':
                monthly_data[key]['hazardous'] += 1
    
    # Compute monthly averages
    result = {}
    for key, data in monthly_data.items():
        aqi_list = data['aqi']
        if aqi_list:
            result[key] = {
                'avg_aqi': round(sum(aqi_list) / len(aqi_list), 1),
                'max_aqi': max(aqi_list),
                'min_aqi': min(aqi_list),
                'days_good': data['good'],
                'days_moderate': data['moderate'],
                'days_unhealthy_sens': data['unhealthy_sens'],
                'days_unhealthy': data['unhealthy'],
                'days_very_unhealthy': data['very_unhealthy'],
                'days_hazardous': data['hazardous'],
                'dominant_pollutant': max(data['pollutant'], key=data['pollutant'].get) if data['pollutant'] else None
            }
    
    return result

def main():
    print("=" * 70)
    print("  BULK AIR QUALITY PARSER - EPA AQS Data")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # Get mappings
    print("\nLoading ZIP-County mapping...")
    zip_county_map = get_zip_county_mapping()
    print(f"  Counties with ZIPs: {len(zip_county_map)}")
    
    existing_zips = get_existing_zip_coverage()
    print(f"  ZIPs already with AQ data: {len(existing_zips)}")
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    total_records = 0
    csv_files = sorted([f for f in os.listdir(AQ_DIR) if f.endswith('.csv')])
    
    for csv_file in csv_files:
        filepath = os.path.join(AQ_DIR, csv_file)
        year = int(csv_file.split('_')[-1].replace('.csv', ''))
        
        print(f"\n--- Processing {csv_file} ---")
        monthly_data = parse_epa_csv(filepath)
        print(f"  Parsed {len(monthly_data)} county-month records")
        
        year_records = 0
        new_zips = set()
        
        for (state_fips, county_fips, data_year, month), stats in monthly_data.items():
            county_key = (state_fips, county_fips)
            if county_key not in zip_county_map:
                continue
            
            # Get all ZIPs for this county
            zip_codes = zip_county_map[county_key]
            
            for zip_code in zip_codes:
                # Insert data for each ZIP in the county
                cur.execute("""
                    INSERT OR IGNORE INTO air_quality_monthly 
                    (zip_code, year, month, state_fips, county_fips, avg_aqi, max_aqi, min_aqi,
                     days_good, days_moderate, days_unhealthy_sensitive, days_unhealthy,
                     days_very_unhealthy, days_hazardous, dominant_pollutant)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (zip_code, data_year, month, state_fips, county_fips,
                      stats['avg_aqi'], stats['max_aqi'], stats['min_aqi'],
                      stats['days_good'], stats['days_moderate'], stats['days_unhealthy_sens'],
                      stats['days_unhealthy'], stats['days_very_unhealthy'], stats['days_hazardous'],
                      stats['dominant_pollutant']))
                
                if cur.rowcount > 0:
                    year_records += 1
                    new_zips.add(zip_code)
        
        conn.commit()
        total_records += year_records
        print(f"  Inserted: {year_records} records for {len(new_zips)} ZIPs")
    
    # Final stats
    cur.execute("SELECT COUNT(DISTINCT zip_code) FROM air_quality_monthly")
    covered = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT zip_code) FROM zip_county_mapping")
    total = cur.fetchone()[0]
    
    print("\n" + "=" * 70)
    print(f"  COMPLETE!")
    print(f"  Air Quality coverage: {covered}/{total} ZIPs ({covered/total*100:.1f}%)")
    print(f"  Total records added: {total_records}")
    print(f"  Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    conn.close()

if __name__ == "__main__":
    main()
