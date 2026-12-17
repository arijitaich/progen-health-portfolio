from pathlib import Path
import sqlite3
conn = sqlite3.connect(str(Path(__file__).resolve().parents[1] / "insurer-platform/progen_adherence.db"))
c = conn.cursor()

# Clear caches for testing
c.execute('DELETE FROM prediction_cache')
print(f'Cleared {c.rowcount} cache entries')

# Check current population data for both ZIPs
c.execute("SELECT zip_code, total_population FROM census_acs_data WHERE zip_code IN ('10001', '02101')")
rows = c.fetchall()
print(f'Current population data: {rows}')

conn.commit()
conn.close()
