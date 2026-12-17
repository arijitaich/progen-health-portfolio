"""
Database Schema Manager for Background Process Service
Creates and manages tables for all environmental data services
"""

import sqlite3
import os
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

# Database path - the main progen_adherence.db
DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "insurer-platform",
    "progen_adherence.db"
)

def get_connection():
    """Get database connection with optimized settings"""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=10000")
    conn.row_factory = sqlite3.Row
    return conn

def create_all_tables():
    """Create all tables for environmental data storage"""
    conn = get_connection()
    cursor = conn.cursor()
    
    logger.info("Creating database tables for environmental data...")
    
    # Climate Monthly Data Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS climate_monthly_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            
            -- Temperature (Celsius)
            avg_temp_c REAL,
            min_temp_c REAL,
            max_temp_c REAL,
            temp_std_dev REAL,
            
            -- Precipitation (mm)
            total_precipitation_mm REAL,
            max_daily_precip_mm REAL,
            rain_days INTEGER,
            
            -- Humidity (%)
            avg_relative_humidity REAL,
            min_relative_humidity REAL,
            max_relative_humidity REAL,
            
            -- Wind (km/h)
            avg_wind_speed_kmh REAL,
            max_wind_gust_kmh REAL,
            
            -- Extreme Weather Events
            heat_wave_days INTEGER,
            cold_snap_days INTEGER,
            heavy_rain_events INTEGER,
            high_wind_events INTEGER,
            
            -- Solar/UV
            avg_uv_index REAL,
            max_uv_index REAL,
            sunshine_hours REAL,
            
            -- Pressure
            avg_pressure_hpa REAL,
            
            -- Data Quality
            data_source VARCHAR(100),
            data_quality VARCHAR(20),
            
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            
            UNIQUE(zip_code, year, month)
        )
    """)
    logger.info("  ✓ Created climate_monthly_data table")
    
    # Air Pollution Monthly Data Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pollution_monthly_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            
            -- Criteria Pollutants
            avg_pm25 REAL,
            max_pm25 REAL,
            avg_pm10 REAL,
            max_pm10 REAL,
            avg_ozone_ppb REAL,
            max_ozone_ppb REAL,
            avg_no2_ppb REAL,
            max_no2_ppb REAL,
            avg_so2_ppb REAL,
            max_so2_ppb REAL,
            avg_co_ppm REAL,
            max_co_ppm REAL,
            
            -- Air Quality Index
            avg_aqi REAL,
            max_aqi REAL,
            good_days INTEGER,
            moderate_days INTEGER,
            unhealthy_sensitive_days INTEGER,
            unhealthy_days INTEGER,
            very_unhealthy_days INTEGER,
            hazardous_days INTEGER,
            
            -- VOCs (Volatile Organic Compounds)
            avg_total_voc_ppbc REAL,
            avg_benzene_ppb REAL,
            avg_toluene_ppb REAL,
            avg_formaldehyde_ppb REAL,
            avg_ethylbenzene_ppb REAL,
            avg_xylene_ppb REAL,
            avg_acetaldehyde_ppb REAL,
            
            -- Heavy Metals (µg/m³ or ng/m³)
            avg_lead_ug_m3 REAL,
            avg_arsenic_ng_m3 REAL,
            avg_mercury_ng_m3 REAL,
            avg_cadmium_ng_m3 REAL,
            avg_chromium_ng_m3 REAL,
            avg_nickel_ng_m3 REAL,
            
            -- PAHs (ng/m³)
            avg_total_pah_ng_m3 REAL,
            avg_benzo_a_pyrene_ng_m3 REAL,
            avg_naphthalene_ng_m3 REAL,
            
            -- Data Quality
            data_source VARCHAR(100),
            is_modeled BOOLEAN,
            confidence VARCHAR(20),
            
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            
            UNIQUE(zip_code, year, month)
        )
    """)
    logger.info("  ✓ Created pollution_monthly_data table")
    
    # Water Pollution Monthly Data Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS water_monthly_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            
            -- Basic Water Quality
            avg_ph REAL,
            min_ph REAL,
            max_ph REAL,
            avg_dissolved_oxygen_mg_l REAL,
            avg_turbidity_ntu REAL,
            avg_temperature_c REAL,
            avg_conductivity_us_cm REAL,
            
            -- Nutrients
            avg_nitrate_mg_l REAL,
            max_nitrate_mg_l REAL,
            avg_nitrite_mg_l REAL,
            avg_ammonia_mg_l REAL,
            avg_phosphorus_mg_l REAL,
            
            -- Bacteria (CFU/100mL)
            avg_e_coli_cfu REAL,
            max_e_coli_cfu REAL,
            avg_total_coliform_cfu REAL,
            avg_enterococci_cfu REAL,
            
            -- Heavy Metals (µg/L)
            avg_lead_ug_l REAL,
            max_lead_ug_l REAL,
            avg_arsenic_ug_l REAL,
            avg_mercury_ug_l REAL,
            avg_cadmium_ug_l REAL,
            avg_chromium_ug_l REAL,
            avg_copper_ug_l REAL,
            
            -- Contaminants
            avg_pfas_ppt REAL,
            avg_chloride_mg_l REAL,
            avg_fluoride_mg_l REAL,
            avg_sulfate_mg_l REAL,
            avg_hardness_mg_l REAL,
            avg_tds_mg_l REAL,
            
            -- Pesticides & Organics (µg/L)
            avg_atrazine_ug_l REAL,
            avg_glyphosate_ug_l REAL,
            avg_total_thm_ug_l REAL,
            
            -- Quality Indices
            water_quality_index REAL,
            drinking_water_compliant BOOLEAN,
            
            -- Data Quality
            data_source VARCHAR(100),
            monitoring_sites INTEGER,
            is_modeled BOOLEAN,
            
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            
            UNIQUE(zip_code, year, month)
        )
    """)
    logger.info("  ✓ Created water_monthly_data table")
    
    # Ground Pollution Data Table (less granular - typically annual or per-site)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ground_pollution_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code VARCHAR(10) NOT NULL,
            year INTEGER NOT NULL,
            
            -- Contaminated Sites
            superfund_sites_count INTEGER,
            brownfield_sites_count INTEGER,
            lust_sites_count INTEGER,
            rcra_sites_count INTEGER,
            total_contaminated_sites INTEGER,
            nearest_superfund_miles REAL,
            
            -- Soil Contaminants (mg/kg)
            avg_soil_lead_mg_kg REAL,
            avg_soil_arsenic_mg_kg REAL,
            avg_soil_mercury_mg_kg REAL,
            avg_soil_cadmium_mg_kg REAL,
            avg_total_petroleum_mg_kg REAL,
            avg_pcb_mg_kg REAL,
            
            -- TRI (Toxic Release Inventory)
            tri_facilities_count INTEGER,
            tri_air_releases_lbs REAL,
            tri_water_releases_lbs REAL,
            tri_land_releases_lbs REAL,
            tri_total_releases_lbs REAL,
            
            -- Risk Assessment
            soil_contamination_risk VARCHAR(20),
            groundwater_risk VARCHAR(20),
            
            -- Data Quality
            data_source VARCHAR(100),
            
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            
            UNIQUE(zip_code, year)
        )
    """)
    logger.info("  ✓ Created ground_pollution_data table")
    
    # Data Fetch Progress Tracking Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS data_fetch_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_type VARCHAR(50) NOT NULL,
            zip_code VARCHAR(10) NOT NULL,
            last_fetched_year INTEGER,
            last_fetched_month INTEGER,
            total_records INTEGER DEFAULT 0,
            status VARCHAR(20) DEFAULT 'pending',
            error_message TEXT,
            last_fetch_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            
            UNIQUE(data_type, zip_code)
        )
    """)
    logger.info("  ✓ Created data_fetch_progress table")
    
    # Fetch Run Log Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS fetch_run_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id VARCHAR(50) NOT NULL,
            data_type VARCHAR(50),
            started_at DATETIME NOT NULL,
            completed_at DATETIME,
            total_zips INTEGER,
            processed_zips INTEGER,
            total_records_fetched INTEGER,
            total_records_inserted INTEGER,
            skipped_existing INTEGER,
            errors_count INTEGER,
            status VARCHAR(20),
            error_log TEXT,
            
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    logger.info("  ✓ Created fetch_run_log table")
    
    # Create indices for performance
    logger.info("Creating indices for performance...")
    
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_climate_zip_year_month ON climate_monthly_data(zip_code, year, month)",
        "CREATE INDEX IF NOT EXISTS idx_pollution_zip_year_month ON pollution_monthly_data(zip_code, year, month)",
        "CREATE INDEX IF NOT EXISTS idx_water_zip_year_month ON water_monthly_data(zip_code, year, month)",
        "CREATE INDEX IF NOT EXISTS idx_ground_zip_year ON ground_pollution_data(zip_code, year)",
        "CREATE INDEX IF NOT EXISTS idx_progress_type_zip ON data_fetch_progress(data_type, zip_code)",
    ]
    
    for idx_sql in indices:
        cursor.execute(idx_sql)
    
    logger.info("  ✓ Created all indices")
    
    conn.commit()
    conn.close()
    
    logger.info("Database schema setup complete!")
    return True


def get_all_zip_codes():
    """Get all ZIP codes from the database"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT postcode FROM zip_code_geometry ORDER BY postcode")
    zips = [row[0] for row in cursor.fetchall()]
    conn.close()
    return zips


def get_zip_coordinates(zip_code: str):
    """Get coordinates for a ZIP code"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT lat, lon, country_code FROM zip_code_geometry WHERE postcode = ?",
        (zip_code,)
    )
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {"lat": row[0], "lon": row[1], "country_code": row[2]}
    return None


def get_existing_months(data_type: str, zip_code: str):
    """Get set of (year, month) tuples already in database for a ZIP code"""
    table_map = {
        "climate": "climate_monthly_data",
        "pollution": "pollution_monthly_data",
        "water": "water_monthly_data",
    }
    
    table = table_map.get(data_type)
    if not table:
        return set()
    
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT year, month FROM {table} WHERE zip_code = ?",
        (zip_code,)
    )
    existing = {(row[0], row[1]) for row in cursor.fetchall()}
    conn.close()
    return existing


def get_existing_years_ground(zip_code: str):
    """Get set of years already in database for ground pollution"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT year FROM ground_pollution_data WHERE zip_code = ?",
        (zip_code,)
    )
    existing = {row[0] for row in cursor.fetchall()}
    conn.close()
    return existing


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    create_all_tables()
    
    zips = get_all_zip_codes()
    print(f"\nTotal ZIP codes available: {len(zips)}")
    print(f"Sample: {zips[:10]}")
