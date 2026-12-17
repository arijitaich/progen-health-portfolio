import sqlite3

conn = sqlite3.connect('progen_adherence.db')
c = conn.cursor()

tables = [
    'census_acs_data',
    'census_sahie_data',
    'census_saipe_data',
    'census_cre_data',
    'zbp_data',
    'zip_county_mapping'
]

print('📊 Census Data Table Counts')
print('=' * 50)

total = 0
for table in tables:
    count = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"{table:30s}: {count:,}")
    total += count

print('=' * 50)
print(f"{'TOTAL RECORDS':30s}: {total:,}")

conn.close()
