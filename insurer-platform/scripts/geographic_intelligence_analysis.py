"""
Geographic Intelligence Analysis for ProGen Health Platform
Demonstrates practical use cases for zip_code_geometry data
"""
import sqlite3
import json
from math import radians, sin, cos, sqrt, atan2

conn = sqlite3.connect('progen_adherence.db')
cursor = conn.cursor()

print("\n" + "="*70)
print("  GEOGRAPHIC INTELLIGENCE OPPORTUNITIES")
print("  ProGen Health Adherence Platform")
print("="*70)

# ============================================================
# USE CASE 1: Identify Rural/Isolated Areas (High Risk for Adherence)
# ============================================================
print("\n\n📍 USE CASE 1: Rural/Isolated Areas (Adherence Risk)")
print("-"*60)

# Large area + low population = rural/isolated
cursor.execute("""
    SELECT 
        g.postcode,
        g.area / 1000000.0 as area_sq_km,
        a.total_population,
        CASE 
            WHEN a.total_population > 0 THEN g.area / 1000000.0 / a.total_population 
            ELSE 0 
        END as sq_km_per_person,
        z.pharmacy_access,
        z.healthcare_access
    FROM zip_code_geometry g
    JOIN census_acs_data a ON g.postcode = a.zip_code
    JOIN zbp_data z ON g.postcode = z.zip_code
    WHERE a.total_population > 100
    ORDER BY sq_km_per_person DESC
    LIMIT 10
""")

print("\nTop 10 Most Rural/Isolated ZIPs (High Non-Adherence Risk):")
print(f"{'ZIP':<10} {'Area km²':<12} {'Population':<12} {'km²/person':<12} {'Pharmacy':<12} {'Healthcare'}")
for row in cursor.fetchall():
    print(f"{row[0]:<10} {row[1]:>10,.1f} {row[2]:>10,} {row[3]:>10.2f} {row[4] or 'unknown':<12} {row[5] or 'unknown'}")

# ============================================================
# USE CASE 2: Healthcare Desert Detection
# ============================================================
print("\n\n🏥 USE CASE 2: Healthcare Deserts (No Facilities)")
print("-"*60)

cursor.execute("""
    SELECT 
        g.postcode,
        m.county_name,
        m.state_name,
        a.total_population,
        z.healthcare_access,
        z.pharmacy_access,
        z.food_access
    FROM zip_code_geometry g
    JOIN census_acs_data a ON g.postcode = a.zip_code
    JOIN zbp_data z ON g.postcode = z.zip_code
    JOIN zip_county_mapping m ON g.postcode = m.zip_code
    WHERE z.healthcare_access = 'limited' 
      AND z.pharmacy_access = 'limited'
      AND a.total_population > 5000
    ORDER BY a.total_population DESC
    LIMIT 10
""")

print("\nHigh Population ZIPs with Limited Healthcare & Pharmacy Access:")
print(f"{'ZIP':<10} {'County':<25} {'State':<6} {'Population':<12} {'Food Access'}")
for row in cursor.fetchall():
    print(f"{row[0]:<10} {row[1][:24]:<25} {row[2]:<6} {row[3]:>10,} {row[6] or 'unknown'}")

# ============================================================
# USE CASE 3: High Vulnerability Clusters
# ============================================================
print("\n\n⚠️  USE CASE 3: High Vulnerability Geographic Clusters")
print("-"*60)

cursor.execute("""
    SELECT 
        m.state_name,
        COUNT(DISTINCT g.postcode) as zip_count,
        SUM(a.total_population) as total_pop,
        AVG(c.vulnerability_score) as avg_vulnerability,
        AVG(s.poverty_rate_pct) as avg_poverty,
        AVG(h.uninsured_percentage) as avg_uninsured
    FROM zip_code_geometry g
    JOIN zip_county_mapping m ON g.postcode = m.zip_code
    JOIN census_acs_data a ON g.postcode = a.zip_code
    JOIN census_cre_data c ON m.state_fips = c.state_fips AND m.county_fips = c.county_fips
    JOIN census_saipe_data s ON m.state_fips = s.state_fips AND m.county_fips = s.county_fips
    JOIN census_sahie_data h ON m.state_fips = h.state_fips AND m.county_fips = h.county_fips
    GROUP BY m.state_name
    HAVING COUNT(DISTINCT g.postcode) > 100
    ORDER BY avg_vulnerability DESC
    LIMIT 10
""")

print("\nTop 10 States by Average Vulnerability Score:")
print(f"{'State':<6} {'ZIPs':<8} {'Population':<15} {'Vulnerability':<15} {'Poverty%':<12} {'Uninsured%'}")
for row in cursor.fetchall():
    print(f"{row[0]:<6} {row[1]:>6} {row[2]:>13,} {row[3]:>13.3f} {row[4]:>10.1f}% {row[5]:>10.1f}%")

# ============================================================
# USE CASE 4: Distance-Based Pharmacy Access Analysis
# ============================================================
print("\n\n📏 USE CASE 4: Geographic Spread Analysis")
print("-"*60)

# Calculate state-level geographic statistics
cursor.execute("""
    SELECT 
        m.state_name,
        COUNT(*) as zip_count,
        SUM(g.area) / 1000000.0 as total_area_km2,
        AVG(g.lat) as center_lat,
        AVG(g.lon) as center_lon,
        SUM(a.total_population) as total_pop
    FROM zip_code_geometry g
    JOIN zip_county_mapping m ON g.postcode = m.zip_code
    JOIN census_acs_data a ON g.postcode = a.zip_code
    GROUP BY m.state_name
    ORDER BY total_area_km2 DESC
    LIMIT 10
""")

print("\nLargest States by Area (More Rural Outreach Needed):")
print(f"{'State':<6} {'ZIPs':<8} {'Area km²':<15} {'Population':<15} {'Pop/km²'}")
for row in cursor.fetchall():
    density = row[5] / row[2] if row[2] > 0 else 0
    print(f"{row[0]:<6} {row[1]:>6} {row[2]:>13,.0f} {row[3]:>13,} {density:>8.1f}")

# ============================================================
# USE CASE 5: Water Area Analysis (Flood/Isolation Risk)
# ============================================================
print("\n\n🌊 USE CASE 5: High Water Area ZIPs (Potential Isolation Risk)")
print("-"*60)

cursor.execute("""
    SELECT 
        g.postcode,
        m.county_name,
        m.state_name,
        g.awater20 / 1000000.0 as water_km2,
        g.aland20 / 1000000.0 as land_km2,
        ROUND(g.awater20 * 100.0 / (g.awater20 + g.aland20), 1) as water_pct,
        a.total_population
    FROM zip_code_geometry g
    JOIN zip_county_mapping m ON g.postcode = m.zip_code
    JOIN census_acs_data a ON g.postcode = a.zip_code
    WHERE g.awater20 > 0 AND a.total_population > 1000
    ORDER BY water_pct DESC
    LIMIT 10
""")

print("\nZIPs with Highest Water Coverage (Island/Coastal Isolation Risk):")
print(f"{'ZIP':<10} {'County':<20} {'State':<6} {'Water%':<10} {'Population'}")
for row in cursor.fetchall():
    print(f"{row[0]:<10} {row[1][:19]:<20} {row[2]:<6} {row[5]:>7.1f}% {row[6]:>10,}")

# ============================================================
# USE CASE 6: Mapping-Ready Data Export
# ============================================================
print("\n\n🗺️  USE CASE 6: Map Visualization Data")
print("-"*60)

cursor.execute("""
    SELECT 
        g.postcode,
        g.lat,
        g.lon,
        a.total_population,
        a.poverty_rate_pct,
        z.pharmacy_access,
        c.risk_level
    FROM zip_code_geometry g
    JOIN census_acs_data a ON g.postcode = a.zip_code
    JOIN zbp_data z ON g.postcode = z.zip_code
    JOIN zip_county_mapping m ON g.postcode = m.zip_code
    JOIN census_cre_data c ON m.state_fips = c.state_fips AND m.county_fips = c.county_fips
    WHERE a.total_population > 10000
    LIMIT 5
""")

print("\nSample Map-Ready Data (for frontend heat maps):")
print(f"{'ZIP':<10} {'Lat':<12} {'Lon':<12} {'Population':<12} {'Poverty%':<10} {'Pharmacy':<10} {'Risk'}")
for row in cursor.fetchall():
    print(f"{row[0]:<10} {row[1]:<12.6f} {row[2]:<12.6f} {row[3]:>10,} {row[4] or 0:>8.1f}% {row[5] or 'unknown':<10} {row[6]}")

# ============================================================
# SUMMARY: Platform Enhancement Opportunities
# ============================================================
print("\n\n" + "="*70)
print("  RECOMMENDED PLATFORM ENHANCEMENTS")
print("="*70)

recommendations = """
1. 📊 GEOGRAPHIC DASHBOARD
   - Add interactive map showing patient distribution by ZIP
   - Heat map overlay for adherence rates, risk scores, poverty
   - Click on ZIP to see detailed Census + patient data

2. 🎯 TARGETED OUTREACH
   - Identify rural/isolated patients needing mail-order pharmacy
   - Flag patients in healthcare deserts for extra support
   - Prioritize outreach by geographic vulnerability

3. 📍 DISTANCE-BASED RISK FACTORS
   - Calculate patient distance to nearest pharmacy using lat/lon
   - Add "pharmacy distance" as risk factor for non-adherence
   - Identify patients who need transportation assistance

4. 🏥 SERVICE AREA PLANNING
   - Map coverage gaps by region
   - Identify counties/ZIPs needing mobile health clinics
   - Plan new pharmacy partner locations

5. 📈 REGIONAL PERFORMANCE REPORTS
   - STARS measures broken down by state/county
   - Compare urban vs rural adherence rates
   - Benchmark against similar geographic areas

6. 🌊 NATURAL DISASTER PREPAREDNESS
   - Flag high water-area ZIPs for hurricane/flood risk
   - Pre-position medication supplies before storms
   - Proactive outreach to isolated areas

7. 🔍 PATIENT LOOKUP ENHANCEMENT
   - Show ZIP boundary on patient detail page
   - Display nearby pharmacies/healthcare facilities
   - Show drive time estimates to services
"""
print(recommendations)

# Get some stats for summary
cursor.execute("SELECT COUNT(*) FROM zip_code_geometry")
zip_count = cursor.fetchone()[0]

cursor.execute("""
    SELECT COUNT(*) FROM zbp_data 
    WHERE pharmacy_access = 'limited' OR healthcare_access = 'limited'
""")
limited_access = cursor.fetchone()[0]

cursor.execute("""
    SELECT COUNT(DISTINCT state_name) FROM zip_county_mapping
""")
state_count = cursor.fetchone()[0]

print("\n" + "="*70)
print("  DATA AVAILABLE FOR THESE FEATURES")
print("="*70)
print(f"""
  ✅ {zip_count:,} ZIP code boundaries with lat/lon coordinates
  ✅ {limited_access:,} ZIPs with limited pharmacy/healthcare access
  ✅ {state_count} states with full Census data coverage
  ✅ County-level vulnerability, poverty, and insurance data
  ✅ GeoJSON polygons ready for map visualization
""")

conn.close()
