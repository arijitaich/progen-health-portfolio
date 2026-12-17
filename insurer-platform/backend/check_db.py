import sqlite3

conn = sqlite3.connect('progen_adherence.db')
c = conn.cursor()

# List tables
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [t[0] for t in c.fetchall()]
print('Tables:', tables)

# Check each table for zip_code column
for table in tables:
    c.execute(f"PRAGMA table_info({table})")
    columns = [col[1] for col in c.fetchall()]
    if 'zip_code' in columns or 'zip' in columns or 'zipcode' in columns:
        print(f'\nTable {table} has ZIP column')
        zip_col = 'zip_code' if 'zip_code' in columns else ('zip' if 'zip' in columns else 'zipcode')
        c.execute(f"SELECT COUNT(DISTINCT {zip_col}) FROM {table}")
        count = c.fetchone()[0]
        print(f'  Unique ZIPs: {count}')
        c.execute(f"SELECT DISTINCT {zip_col} FROM {table}")
        zips = [r[0] for r in c.fetchall()]
        print(f'  ZIPs: {zips}')

# Check patients table specifically
if 'patients' in tables:
    print('\n=== PATIENTS TABLE ===')
    c.execute("PRAGMA table_info(patients)")
    print('Columns:', [col[1] for col in c.fetchall()])
    c.execute("SELECT COUNT(*) FROM patients")
    print('Total patients:', c.fetchone()[0])

conn.close()
