import sqlite3
import json

conn = sqlite3.connect('progen_adherence.db')
cursor = conn.cursor()

# Get table schema
print('\n=== zip_code_geometry Table Structure ===\n')
schema = cursor.execute("PRAGMA table_info(zip_code_geometry);").fetchall()
for col in schema:
    col_id, name, type_, not_null, default, pk = col
    print(f'{name:20} {type_:15} {"PRIMARY KEY" if pk else ""} {"NOT NULL" if not_null else ""}')

# Get record count
count = cursor.execute("SELECT COUNT(*) FROM zip_code_geometry;").fetchone()[0]
print(f'\nTotal Records: {count:,}')

# Get a sample record
print('\n=== Sample Record (ZIP 90210) ===\n')
sample = cursor.execute("SELECT * FROM zip_code_geometry WHERE postcode = '90210';").fetchone()

if sample:
    columns = [desc[0] for desc in cursor.description]
    for col, val in zip(columns, sample):
        if col == 'geometry':
            # Parse and show structure of GeoJSON
            try:
                geom = json.loads(val)
                print(f'{col:20} GeoJSON Object:')
                print(f'  {"type":18} {geom.get("type")}')
                print(f'  {"coordinates":18} {len(geom.get("coordinates", [[]]))} polygon(s)')
                if geom.get("coordinates"):
                    first_ring = geom["coordinates"][0]
                    print(f'  {"first polygon":18} {len(first_ring)} coordinate pairs')
                    print(f'  {"sample coords":18} [{first_ring[0][0]:.6f}, {first_ring[0][1]:.6f}], ...')
            except:
                print(f'{col:20} {str(val)[:100]}...')
        elif isinstance(val, str) and len(val) > 80:
            print(f'{col:20} {val[:80]}...')
        else:
            print(f'{col:20} {val}')

conn.close()
