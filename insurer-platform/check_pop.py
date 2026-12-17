from pathlib import Path
import sqlite3
conn = sqlite3.connect(str(Path(__file__).resolve().parents[1] / "insurer-platform/progen_adherence.db"))
c = conn.cursor()

# Check tables
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in c.fetchall()]
print('Tables:', tables)

# Check census_enriched
if 'census_enriched' in tables:
    c.execute('SELECT COUNT(*) FROM census_enriched')
    print(f'\ncensus_enriched: {c.fetchone()[0]} rows')
    c.execute('SELECT zip_code, total_population FROM census_enriched WHERE zip_code IN ("10001", "02101")')
    rows = c.fetchall()
    print(f'  10001/02101 data: {rows}')

# Check census_acs_data
if 'census_acs_data' in tables:
    c.execute('SELECT COUNT(*) FROM census_acs_data')
    print(f'\ncensus_acs_data: {c.fetchone()[0]} rows')
    c.execute('SELECT zip_code, total_population FROM census_acs_data WHERE zip_code IN ("10001", "02101")')
    rows = c.fetchall()
    print(f'  10001/02101 data: {rows}')

# Check zip_county_mapping
if 'zip_county_mapping' in tables:
    c.execute('SELECT COUNT(*) FROM zip_county_mapping')
    print(f'\nzip_county_mapping: {c.fetchone()[0]} rows')
    c.execute('SELECT * FROM zip_county_mapping WHERE zip_code IN ("10001", "02101") LIMIT 5')
    rows = c.fetchall()
    print(f'  10001/02101 data: {rows}')
    
    # Show columns
    c.execute('PRAGMA table_info(zip_county_mapping)')
    cols = [r[1] for r in c.fetchall()]
    print(f'  columns: {cols}')

conn.close()
