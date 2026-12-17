import sqlite3

conn = sqlite3.connect('progen_adherence.db')
c = conn.cursor()

# Get all tables
c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = [t[0] for t in c.fetchall()]

print(f'Found {len(tables)} tables\n')

for table in tables:
    c.execute(f'SELECT COUNT(*) FROM [{table}]')
    count = c.fetchone()[0]
    print(f'=== {table} ({count} rows) ===')
    c.execute(f'PRAGMA table_info([{table}])')
    cols = c.fetchall()
    for col in cols:
        pk = "PK" if col[5] else ""
        nn = "NOT NULL" if col[3] else ""
        print(f'  {col[1]:35} {col[2]:15} {nn:10} {pk}')
    print()

conn.close()
