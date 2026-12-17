"""
Store outbreak data in the insurer-platform database.
This script creates the necessary tables and stores ZIP-level outbreak data.
"""

import sqlite3
import json
import os
from datetime import datetime

# Database path
DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'insurer-platform',
    'progen_adherence.db'
)

def create_tables(conn):
    """Create outbreak data tables if they don't exist."""
    cursor = conn.cursor()
    
    # Main table for monthly outbreak data by ZIP
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS outbreak_monthly_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            disease VARCHAR(255) NOT NULL,
            case_count INTEGER DEFAULT 0,
            source VARCHAR(100),
            confidence VARCHAR(20),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(zip_code, year, month, disease)
        )
    ''')
    
    # Index for fast lookups
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_outbreak_zip_year_month 
        ON outbreak_monthly_data(zip_code, year, month)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_outbreak_disease 
        ON outbreak_monthly_data(disease)
    ''')
    
    # Summary table for ZIP-level metadata
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS outbreak_zip_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL UNIQUE,
            county VARCHAR(255),
            state VARCHAR(2),
            county_fips VARCHAR(5),
            year_range_start INTEGER,
            year_range_end INTEGER,
            total_records INTEGER,
            total_diseases INTEGER,
            data_sources TEXT,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Seasonal patterns table (pre-computed for fast access)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS outbreak_seasonal_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL,
            disease VARCHAR(255) NOT NULL,
            peak_month INTEGER,
            peak_quarter VARCHAR(2),
            q1_cases INTEGER DEFAULT 0,
            q2_cases INTEGER DEFAULT 0,
            q3_cases INTEGER DEFAULT 0,
            q4_cases INTEGER DEFAULT 0,
            total_cases INTEGER DEFAULT 0,
            seasonality_score REAL,
            years_observed INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(zip_code, disease)
        )
    ''')
    
    conn.commit()
    print("[DB] Tables created successfully")


def store_outbreak_data(conn, json_file_path):
    """Store outbreak data from JSON file into database."""
    
    with open(json_file_path, 'r') as f:
        data = json.load(f)
    
    zip_code = data['zip_code']
    county = data.get('county', '')
    state = data.get('state', '')
    county_fips = data.get('county_fips', '')
    
    cursor = conn.cursor()
    
    # Parse year range
    year_range = data.get('year_range', '2005-2025')
    year_start, year_end = map(int, year_range.split('-'))
    
    # Get data sources
    sources_status = data.get('sources_status', {})
    active_sources = [k for k, v in sources_status.items() if v.get('status') == 'success' and v.get('records', 0) > 0]
    
    print(f"[DB] Storing data for ZIP {zip_code}")
    print(f"[DB] County: {county}, State: {state}")
    print(f"[DB] Year range: {year_start}-{year_end}")
    print(f"[DB] Active sources: {active_sources}")
    
    # Store monthly outbreak data
    monthly_data = data.get('monthly_outbreak_data', {})
    records_inserted = 0
    records_updated = 0
    
    for month_key, month_data in monthly_data.items():
        year, month = map(int, month_key.split('-'))
        diseases = month_data.get('diseases', {})
        
        for disease, case_count in diseases.items():
            try:
                cursor.execute('''
                    INSERT INTO outbreak_monthly_data 
                    (zip_code, year, month, disease, case_count, source, confidence)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(zip_code, year, month, disease) 
                    DO UPDATE SET 
                        case_count = excluded.case_count,
                        updated_at = CURRENT_TIMESTAMP
                ''', (zip_code, year, month, disease, case_count, 'mixed', 'medium'))
                
                if cursor.rowcount > 0:
                    records_inserted += 1
            except sqlite3.Error as e:
                print(f"[DB] Error inserting {disease} for {month_key}: {e}")
    
    conn.commit()
    print(f"[DB] Inserted/updated {records_inserted} monthly records")
    
    # Compute and store seasonal patterns
    disease_quarterly = {}
    disease_years = {}
    
    for month_key, month_data in monthly_data.items():
        year, month = map(int, month_key.split('-'))
        quarter = 'Q1' if month <= 3 else 'Q2' if month <= 6 else 'Q3' if month <= 9 else 'Q4'
        
        for disease, cases in month_data.get('diseases', {}).items():
            if disease not in disease_quarterly:
                disease_quarterly[disease] = {'Q1': 0, 'Q2': 0, 'Q3': 0, 'Q4': 0}
                disease_years[disease] = set()
            
            disease_quarterly[disease][quarter] += cases
            disease_years[disease].add(year)
    
    patterns_inserted = 0
    for disease, quarters in disease_quarterly.items():
        total = sum(quarters.values())
        if total == 0:
            continue
            
        # Find peak quarter
        peak_q = max(quarters.items(), key=lambda x: x[1])
        peak_quarter = peak_q[0]
        
        # Find peak month
        monthly_totals = [0] * 12
        for month_key, month_data in monthly_data.items():
            _, month = map(int, month_key.split('-'))
            monthly_totals[month-1] += month_data.get('diseases', {}).get(disease, 0)
        peak_month = monthly_totals.index(max(monthly_totals)) + 1
        
        # Seasonality score (how concentrated in peak quarter, 0-1)
        seasonality_score = peak_q[1] / total if total > 0 else 0
        
        try:
            cursor.execute('''
                INSERT INTO outbreak_seasonal_patterns
                (zip_code, disease, peak_month, peak_quarter, q1_cases, q2_cases, q3_cases, q4_cases, 
                 total_cases, seasonality_score, years_observed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(zip_code, disease)
                DO UPDATE SET
                    peak_month = excluded.peak_month,
                    peak_quarter = excluded.peak_quarter,
                    q1_cases = excluded.q1_cases,
                    q2_cases = excluded.q2_cases,
                    q3_cases = excluded.q3_cases,
                    q4_cases = excluded.q4_cases,
                    total_cases = excluded.total_cases,
                    seasonality_score = excluded.seasonality_score,
                    years_observed = excluded.years_observed
            ''', (
                zip_code, disease, peak_month, peak_quarter,
                quarters['Q1'], quarters['Q2'], quarters['Q3'], quarters['Q4'],
                total, seasonality_score, len(disease_years[disease])
            ))
            patterns_inserted += 1
        except sqlite3.Error as e:
            print(f"[DB] Error inserting pattern for {disease}: {e}")
    
    conn.commit()
    print(f"[DB] Inserted/updated {patterns_inserted} seasonal patterns")
    
    # Update ZIP summary
    total_diseases = len(disease_quarterly)
    total_records = sum(
        len(m.get('diseases', {})) 
        for m in monthly_data.values()
    )
    
    cursor.execute('''
        INSERT INTO outbreak_zip_summary
        (zip_code, county, state, county_fips, year_range_start, year_range_end,
         total_records, total_diseases, data_sources, last_updated)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(zip_code)
        DO UPDATE SET
            county = excluded.county,
            state = excluded.state,
            county_fips = excluded.county_fips,
            year_range_start = excluded.year_range_start,
            year_range_end = excluded.year_range_end,
            total_records = excluded.total_records,
            total_diseases = excluded.total_diseases,
            data_sources = excluded.data_sources,
            last_updated = CURRENT_TIMESTAMP
    ''', (
        zip_code, county, state, county_fips, year_start, year_end,
        total_records, total_diseases, json.dumps(active_sources), datetime.now()
    ))
    
    conn.commit()
    print(f"[DB] Updated ZIP summary")
    
    return {
        'zip_code': zip_code,
        'monthly_records': records_inserted,
        'seasonal_patterns': patterns_inserted,
        'total_diseases': total_diseases
    }


def verify_data(conn, zip_code):
    """Verify stored data."""
    cursor = conn.cursor()
    
    print(f"\n[DB] === Verification for ZIP {zip_code} ===")
    
    # Check monthly data
    cursor.execute('''
        SELECT COUNT(*), COUNT(DISTINCT disease), MIN(year), MAX(year)
        FROM outbreak_monthly_data WHERE zip_code = ?
    ''', (zip_code,))
    row = cursor.fetchone()
    print(f"[DB] Monthly records: {row[0]}")
    print(f"[DB] Unique diseases: {row[1]}")
    print(f"[DB] Year range: {row[2]}-{row[3]}")
    
    # Check monthly coverage
    cursor.execute('''
        SELECT COUNT(DISTINCT year || '-' || month)
        FROM outbreak_monthly_data WHERE zip_code = ?
    ''', (zip_code,))
    months = cursor.fetchone()[0]
    print(f"[DB] Months with data: {months}/252 (100% = 21 years)")
    
    # Check seasonal patterns
    cursor.execute('''
        SELECT COUNT(*) FROM outbreak_seasonal_patterns WHERE zip_code = ?
    ''', (zip_code,))
    patterns = cursor.fetchone()[0]
    print(f"[DB] Seasonal patterns: {patterns}")
    
    # Top diseases
    cursor.execute('''
        SELECT disease, SUM(case_count) as total
        FROM outbreak_monthly_data WHERE zip_code = ?
        GROUP BY disease ORDER BY total DESC LIMIT 10
    ''', (zip_code,))
    print(f"\n[DB] Top 10 Diseases:")
    for row in cursor.fetchall():
        print(f"  {row[0]}: {row[1]:,} cases")


def main():
    """Main entry point."""
    print("="*60)
    print("OUTBREAK DATA STORAGE")
    print("="*60)
    
    # Connect to database
    print(f"\n[DB] Connecting to: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    
    # Create tables
    create_tables(conn)
    
    # Store data for ZIP 10001
    json_file = os.path.join(os.path.dirname(__file__), 'outbreak_data_10001.json')
    
    if os.path.exists(json_file):
        print(f"\n[DB] Loading: {json_file}")
        result = store_outbreak_data(conn, json_file)
        print(f"\n[DB] Storage complete: {result}")
        
        # Verify
        verify_data(conn, result['zip_code'])
    else:
        print(f"[DB] ERROR: File not found: {json_file}")
    
    conn.close()
    print("\n[DB] Done!")


if __name__ == '__main__':
    main()
