import sqlite3

conn = sqlite3.connect('progen_adherence.db')
cursor = conn.cursor()

tables = cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;").fetchall()

print('\n=== Database Tables ===\n')
for i, table in enumerate(tables, 1):
    print(f'{i:2}. {table[0]}')

print(f'\nTotal: {len(tables)} tables')

conn.close()
