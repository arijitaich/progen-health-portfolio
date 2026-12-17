"""Check all Census data table counts in the database"""

import asyncio
from sqlalchemy import select, func
from backend.database import db_async_session
from backend.models import (
    ZipCodeGeometry,
    CensusACSData,
    ZBPData,
    ZipCountyMapping,
    CensusSAHIEData,
    CensusSAIPEData,
    CensusCREData
)


async def check_all_tables():
    """Check record counts in all Census data tables"""
    
    async with db_async_session() as session:
        # Check ZIP code geometry
        result = await session.execute(select(func.count()).select_from(ZipCodeGeometry))
        zip_geom_count = result.scalar()
        
        # Check ACS data
        result = await session.execute(select(func.count()).select_from(CensusACSData))
        acs_count = result.scalar()
        
        # Check ZBP data
        result = await session.execute(select(func.count()).select_from(ZBPData))
        zbp_count = result.scalar()
        
        # Check ZIP-County mappings
        result = await session.execute(select(func.count()).select_from(ZipCountyMapping))
        mapping_count = result.scalar()
        
        # Check SAHIE data
        result = await session.execute(select(func.count()).select_from(CensusSAHIEData))
        sahie_count = result.scalar()
        
        # Check SAIPE data
        result = await session.execute(select(func.count()).select_from(CensusSAIPEData))
        saipe_count = result.scalar()
        
        # Check CRE data
        result = await session.execute(select(func.count()).select_from(CensusCREData))
        cre_count = result.scalar()
        
        # Get unique county count from mappings
        result = await session.execute(
            select(func.count(func.distinct(ZipCountyMapping.state_fips + ZipCountyMapping.county_fips)))
        )
        unique_counties = result.scalar()
    
    # Display results
    print("\n" + "="*70)
    print("📊 CENSUS DATA COMPLETENESS CHECK")
    print("="*70 + "\n")
    
    print("ZIP-LEVEL DATA:")
    print(f"  ✓ ZIP Code Geometries:     {zip_geom_count:>8,} records")
    print(f"  ✓ ACS Demographics:        {acs_count:>8,} records")
    print(f"  ✓ ZBP Business Patterns:   {zbp_count:>8,} records")
    
    print("\nZIP-COUNTY RELATIONSHIPS:")
    print(f"  ✓ ZIP-County Mappings:     {mapping_count:>8,} records")
    print(f"  ✓ Unique Counties:         {unique_counties:>8,} counties")
    
    print("\nCOUNTY-LEVEL DATA:")
    print(f"  ✓ SAHIE (Health Insurance): {sahie_count:>8,} records")
    print(f"  ✓ SAIPE (Poverty):          {saipe_count:>8,} records")
    print(f"  ✓ CRE (Vulnerability):      {cre_count:>8,} records")
    
    print("\n" + "="*70)
    print("DATA QUALITY ASSESSMENT:")
    print("="*70 + "\n")
    
    # Assess completeness
    expected_zips = 33791
    expected_counties_min = 3000
    expected_counties_max = 3300
    
    issues = []
    
    if zip_geom_count < expected_zips:
        issues.append(f"⚠️  Missing {expected_zips - zip_geom_count:,} ZIP geometries")
    
    if acs_count < expected_zips - 100:
        issues.append(f"⚠️  Missing {expected_zips - acs_count:,} ACS records")
    
    if zbp_count < expected_zips - 100:
        issues.append(f"⚠️  Missing {expected_zips - zbp_count:,} ZBP records")
    
    if mapping_count < expected_zips - 500:
        issues.append(f"⚠️  Missing {expected_zips - mapping_count:,} ZIP-County mappings")
    
    if sahie_count < expected_counties_min:
        issues.append(f"⚠️  SAHIE data incomplete ({sahie_count:,} / ~{expected_counties_min:,} expected)")
    
    if saipe_count < expected_counties_min:
        issues.append(f"⚠️  SAIPE data incomplete ({saipe_count:,} / ~{expected_counties_min:,} expected)")
    
    if cre_count < expected_counties_min:
        issues.append(f"⚠️  CRE data incomplete ({cre_count:,} / ~{expected_counties_min:,} expected)")
    
    if issues:
        print("ISSUES FOUND:\n")
        for issue in issues:
            print(f"  {issue}")
        print("\n")
    else:
        print("✅ ALL DATA SOURCES COMPLETE!\n")
        print(f"  • {zip_geom_count:,} ZIP codes with geometry")
        print(f"  • {acs_count:,} ZIP codes with demographics")
        print(f"  • {zbp_count:,} ZIP codes with business data")
        print(f"  • {mapping_count:,} ZIP codes mapped to counties")
        print(f"  • {unique_counties:,} unique counties")
        print(f"  • {sahie_count:,} counties with health insurance data")
        print(f"  • {saipe_count:,} counties with poverty data")
        print(f"  • {cre_count:,} counties with vulnerability data")
        print("\n")
    
    print("="*70 + "\n")
    
    # Sample a few records to verify data quality
    print("SAMPLE DATA VERIFICATION:\n")
    
    async with db_async_session() as session:
        # Get a sample ZIP
        result = await session.execute(
            select(ZipCodeGeometry.postcode, ZipCodeGeometry.lat, ZipCodeGeometry.lon)
            .limit(1)
        )
        sample_zip = result.first()
        
        if sample_zip:
            print(f"Sample ZIP: {sample_zip[0]} (Lat: {sample_zip[1]:.4f}, Lon: {sample_zip[2]:.4f})")
            
            # Check if it has ACS data
            result = await session.execute(
                select(CensusACSData).where(CensusACSData.zip_code == sample_zip[0])
            )
            acs = result.first()
            if acs:
                acs_data = acs[0]
                print(f"  ✓ Has ACS data (Population: {acs_data.total_population:,})")
            else:
                print(f"  ✗ Missing ACS data")
            
            # Check if it has ZBP data
            result = await session.execute(
                select(ZBPData).where(ZBPData.zip_code == sample_zip[0])
            )
            zbp = result.first()
            if zbp:
                zbp_data = zbp[0]
                print(f"  ✓ Has ZBP data (Establishments: {zbp_data.total_establishments})")
            else:
                print(f"  ✗ Missing ZBP data")
            
            # Check if it has county mapping
            result = await session.execute(
                select(ZipCountyMapping).where(ZipCountyMapping.zip_code == sample_zip[0])
            )
            mapping = result.first()
            if mapping:
                map_data = mapping[0]
                print(f"  ✓ Has county mapping ({map_data.county_name})")
                
                # Check county data
                state_fips = map_data.state_fips
                county_fips = map_data.county_fips
                
                result = await session.execute(
                    select(CensusSAHIEData).where(
                        CensusSAHIEData.state_fips == state_fips,
                        CensusSAHIEData.county_fips == county_fips
                    )
                )
                sahie = result.first()
                if sahie:
                    print(f"    ✓ County has SAHIE data (Insured: {sahie[0].insured_percentage:.1f}%)")
                else:
                    print(f"    ✗ County missing SAHIE data")
                
                result = await session.execute(
                    select(CensusSAIPEData).where(
                        CensusSAIPEData.state_fips == state_fips,
                        CensusSAIPEData.county_fips == county_fips
                    )
                )
                saipe = result.first()
                if saipe:
                    print(f"    ✓ County has SAIPE data (Poverty rate: {saipe[0].poverty_rate_pct:.1f}%)")
                else:
                    print(f"    ✗ County missing SAIPE data")
                
                result = await session.execute(
                    select(CensusCREData).where(
                        CensusCREData.state_fips == state_fips,
                        CensusCREData.county_fips == county_fips
                    )
                )
                cre = result.first()
                if cre:
                    print(f"    ✓ County has CRE data (Risk: {cre[0].risk_level})")
                else:
                    print(f"    ✗ County missing CRE data")
            else:
                print(f"  ✗ Missing county mapping")
    
    print("\n" + "="*70 + "\n")


if __name__ == "__main__":
    asyncio.run(check_all_tables())
