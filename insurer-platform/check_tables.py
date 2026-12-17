import sqlite3
conn = sqlite3.connect('progen_adherence.db')
cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cursor.fetchall()]
print("Tables:", tables)

# Check zip_data table structure
if 'zip_data' in tables:
    cursor = conn.execute("PRAGMA table_info(zip_data)")
    print("\nzip_data columns:")
    for col in cursor.fetchall():
        print(f"  {col}")

# Check climate_data
if 'climate_data' in tables:
    cursor = conn.execute("PRAGMA table_info(climate_data)")
    print("\nclimate_data columns:")
    for col in cursor.fetchall():
        print(f"  {col}")

# Check air_quality_data
if 'air_quality_data' in tables:
    cursor = conn.execute("PRAGMA table_info(air_quality_data)")
    print("\nair_quality_data columns:")
    for col in cursor.fetchall():
        print(f"  {col}")

conn.close()
