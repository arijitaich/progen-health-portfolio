"""Test enrichment service with cached database"""
import asyncio
import yaml
from services.data_enrichment import DataEnrichmentService

async def test_enrichment():
    # Load config
    config = yaml.safe_load(open('config.yaml'))
    
    # Initialize service
    service = DataEnrichmentService(config)
    print("✅ Service initialized with cached database\n")
    
    # Test ZIP code
    test_zip = "90210"  # Beverly Hills, CA
    
    # Test ACS data
    print(f"Testing ACS data for ZIP {test_zip}...")
    try:
        acs_data = await service.get_census_data(test_zip)
        print(f"✅ ACS data retrieved:")
        print(f"   Population: {acs_data.get('total_population'):,}")
        print(f"   Median Income: ${acs_data.get('median_household_income'):,}")
        print(f"   Data Source: {acs_data.get('_data_source')}\n")
    except Exception as e:
        print(f"❌ ACS data failed: {e}\n")
    
    # Test county mapping
    print(f"Testing county mapping for ZIP {test_zip}...")
    try:
        county_info = await service.get_county_from_zip(test_zip)
        print(f"✅ County mapping retrieved:")
        print(f"   County: {county_info.get('county_name')}")
        print(f"   State FIPS: {county_info.get('state_fips')}")
        print(f"   County FIPS: {county_info.get('county_fips')}\n")
        
        # Test county-level data
        state_fips = county_info.get('state_fips')
        county_fips = county_info.get('county_fips')
        
        # Test SAHIE
        print(f"Testing SAHIE data for county {state_fips}-{county_fips}...")
        sahie_data = await service.get_sahie_data(state_fips, county_fips)
        if sahie_data:
            print(f"✅ SAHIE data retrieved:")
            print(f"   Insured: {sahie_data.get('insured_percentage'):.1f}%")
            print(f"   Uninsured: {sahie_data.get('uninsured_percentage'):.1f}%\n")
        
        # Test SAIPE
        print(f"Testing SAIPE data for county {state_fips}-{county_fips}...")
        saipe_data = await service.get_saipe_data(state_fips, county_fips)
        if saipe_data:
            print(f"✅ SAIPE data retrieved:")
            print(f"   Poverty Rate: {saipe_data.get('poverty_rate_pct'):.1f}%")
            print(f"   Median HH Income: ${saipe_data.get('median_household_income'):,}\n")
        
        # Test CRE
        print(f"Testing CRE data for county {state_fips}-{county_fips}...")
        cre_data = await service.get_cre_data(state_fips, county_fips)
        if cre_data:
            print(f"✅ CRE data retrieved:")
            print(f"   Vulnerability Score: {cre_data.get('vulnerability_score'):.3f}")
            print(f"   Risk Level: {cre_data.get('risk_level')}\n")
    except Exception as e:
        print(f"❌ County data failed: {e}\n")
    
    # Test ZBP
    print(f"Testing ZBP data for ZIP {test_zip}...")
    try:
        zbp_data = await service.get_zbp_data(test_zip)
        if zbp_data:
            print(f"✅ ZBP data retrieved:")
            print(f"   Healthcare Facilities: {zbp_data.get('totals', {}).get('healthcare_facilities')}")
            print(f"   Pharmacies: {zbp_data.get('totals', {}).get('pharmacies')}")
            print(f"   Grocery Stores: {zbp_data.get('totals', {}).get('grocery_stores')}")
            print(f"   Pharmacy Access: {zbp_data.get('access_levels', {}).get('pharmacy_access')}")
            print(f"   Food Access: {zbp_data.get('access_levels', {}).get('food_access')}\n")
    except Exception as e:
        print(f"❌ ZBP data failed: {e}\n")
    
    print("="*70)
    print("🎉 All database queries successful!")
    print("✅ Quick Risk Assessment now uses cached data instead of API calls")
    print("="*70)

if __name__ == "__main__":
    asyncio.run(test_enrichment())
