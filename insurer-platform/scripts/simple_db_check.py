"""Simple database check script"""
import sqlite3

conn = sqlite3.connect('progen_adherence.db')
cursor = conn.cursor()

tables = [
    ('zip_code_geometry', 'ZIP Geometries'),
    ('census_acs_data', 'ACS Demographics'),
    ('zbp_data', 'ZBP Business Patterns'),
    ('zip_county_mapping', 'ZIP-County Mappings'),
    ('census_sahie_data', 'SAHIE Health Insurance'),
    ('census_saipe_data', 'SAIPE Poverty'),
    ('census_cre_data', 'CRE Vulnerability')
]

print('\n' + '='*70)
print('📊 CENSUS DATA COMPLETENESS CHECK')
print('='*70 + '\n')

for table, name in tables:
    count = cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f'{name:35} {count:>10,} records')

# Get unique counties
unique_counties = cursor.execute("""
    SELECT COUNT(DISTINCT state_fips || '-' || county_fips) 
    FROM zip_county_mapping
""").fetchone()[0]

print(f'\n{"Unique Counties":35} {unique_counties:>10,} counties')

print('\n' + '='*70)
print('DATA QUALITY ASSESSMENT:')
print('='*70 + '\n')

# Expected values
expected_zips = 33791
expected_counties_min = 3000

# Get counts
zip_geom = cursor.execute("SELECT COUNT(*) FROM zip_code_geometry").fetchone()[0]
acs = cursor.execute("SELECT COUNT(*) FROM census_acs_data").fetchone()[0]
zbp = cursor.execute("SELECT COUNT(*) FROM zbp_data").fetchone()[0]
mapping = cursor.execute("SELECT COUNT(*) FROM zip_county_mapping").fetchone()[0]
sahie = cursor.execute("SELECT COUNT(*) FROM census_sahie_data").fetchone()[0]
saipe = cursor.execute("SELECT COUNT(*) FROM census_saipe_data").fetchone()[0]
cre = cursor.execute("SELECT COUNT(*) FROM census_cre_data").fetchone()[0]

issues = []
if zip_geom < expected_zips:
    issues.append(f"⚠️  Missing {expected_zips - zip_geom:,} ZIP geometries")
if acs < expected_zips - 100:
    issues.append(f"⚠️  Missing {expected_zips - acs:,} ACS records")
if zbp < expected_zips - 100:
    issues.append(f"⚠️  Missing {expected_zips - zbp:,} ZBP records")
if mapping < expected_zips - 500:
    issues.append(f"⚠️  Missing {expected_zips - mapping:,} ZIP-County mappings")
if sahie < expected_counties_min:
    issues.append(f"⚠️  SAHIE incomplete ({sahie:,} / ~{expected_counties_min:,} expected)")
if saipe < expected_counties_min:
    issues.append(f"⚠️  SAIPE incomplete ({saipe:,} / ~{expected_counties_min:,} expected)")
if cre < expected_counties_min:
    issues.append(f"⚠️  CRE incomplete ({cre:,} / ~{expected_counties_min:,} expected)")

if issues:
    print('ISSUES FOUND:\n')
    for issue in issues:
        print(f'  {issue}')
    print()
else:
    print('✅ ALL DATA SOURCES COMPLETE!\n')
    print(f'  • {zip_geom:,} ZIP codes with geometry')
    print(f'  • {acs:,} ZIP codes with demographics')
    print(f'  • {zbp:,} ZIP codes with business data')
    print(f'  • {mapping:,} ZIP codes mapped to counties')
    print(f'  • {unique_counties:,} unique counties with data')
    print(f'  • All county-level data present (SAHIE, SAIPE, CRE)')
    print()

print('='*70 + '\n')

conn.close()
