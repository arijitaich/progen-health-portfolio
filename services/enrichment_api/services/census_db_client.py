"""
Census Database Client
Queries cached Census data from the insurer-platform database instead of calling APIs
"""

import os
from typing import Dict, Optional, Any
import logging
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, select, func
from datetime import datetime
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

# Database configuration - direct connection without depending on backend config
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "..", "insurer-platform", "progen_adherence.db")
DATABASE_URL = f"sqlite+aiosqlite:///{DB_PATH}"

# Create async engine
engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

Base = declarative_base()

# Define models (simplified, just for reading data)
class CensusACSData(Base):
    __tablename__ = "census_acs_data"
    id = Column(Integer, primary_key=True)
    zip_code = Column(String(5), unique=True, nullable=False, index=True)
    total_population = Column(Integer)
    median_household_income = Column(Integer)
    population_for_poverty_status = Column(Integer)
    population_below_poverty = Column(Integer)
    poverty_rate_pct = Column(Float)
    population_25_plus_for_education = Column(Integer)
    bachelors_degree_or_higher_count = Column(Integer)
    pct_bachelors_or_higher = Column(Float)
    owner_occupied_units = Column(Integer)
    renter_occupied_units = Column(Integer)
    pct_owner_occupied = Column(Float)
    pct_renter_occupied = Column(Float)
    renter_households_total = Column(Integer)
    renter_households_rent_over_35pct = Column(Integer)
    pct_rent_burdened_renters = Column(Float)
    households_no_vehicle = Column(Integer)
    white_alone_count = Column(Integer)
    black_alone_count = Column(Integer)
    hispanic_latino_origin_count = Column(Integer)
    data_source = Column(String(100))
    data_year = Column(String(4))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime)

class ZBPData(Base):
    __tablename__ = "zbp_data"
    id = Column(Integer, primary_key=True)
    zip_code = Column(String(5), unique=True, nullable=False, index=True)
    ambulatory_health_establishments = Column(Integer)
    ambulatory_health_employees = Column(Integer)
    hospital_establishments = Column(Integer)
    hospital_employees = Column(Integer)
    pharmacy_establishments = Column(Integer)
    pharmacy_employees = Column(Integer)
    grocery_establishments = Column(Integer)
    grocery_employees = Column(Integer)
    healthcare_access = Column(String(20))
    pharmacy_access = Column(String(20))
    food_access = Column(String(20))
    data_year = Column(String(4))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime)

class ZipCountyMapping(Base):
    __tablename__ = "zip_county_mapping"
    id = Column(Integer, primary_key=True)
    zip_code = Column(String(5), unique=True, nullable=False, index=True)
    state_fips = Column(String(2), nullable=False, index=True)
    county_fips = Column(String(3), nullable=False, index=True)
    state_name = Column(String(50))
    county_name = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)

class CensusSAHIEData(Base):
    __tablename__ = "census_sahie_data"
    id = Column(Integer, primary_key=True)
    state_fips = Column(String(2), nullable=False, index=True)
    county_fips = Column(String(3), nullable=False, index=True)
    county_name = Column(String(100))
    insured_count = Column(Float)
    uninsured_count = Column(Float)
    insured_percentage = Column(Float)
    uninsured_percentage = Column(Float)
    data_year = Column(String(4))
    created_at = Column(DateTime, default=datetime.utcnow)

class CensusSAIPEData(Base):
    __tablename__ = "census_saipe_data"
    id = Column(Integer, primary_key=True)
    state_fips = Column(String(2), nullable=False, index=True)
    county_fips = Column(String(3), nullable=False, index=True)
    county_name = Column(String(100))
    total_poverty_count = Column(Integer)
    poverty_rate_pct = Column(Float)
    children_under_18_poverty_count = Column(Integer)
    children_5_17_poverty_count = Column(Integer)
    poverty_universe_count = Column(Integer)
    median_household_income = Column(Integer)
    data_year = Column(String(4))
    created_at = Column(DateTime, default=datetime.utcnow)

class CensusCREData(Base):
    __tablename__ = "census_cre_data"
    id = Column(Integer, primary_key=True)
    state_fips = Column(String(2), nullable=False, index=True)
    county_fips = Column(String(3), nullable=False, index=True)
    county_name = Column(String(100))
    population = Column(Integer)
    zero_components_count = Column(Integer)
    zero_components_pct = Column(Float)
    one_two_components_count = Column(Integer)
    one_two_components_pct = Column(Float)
    three_plus_components_count = Column(Integer)
    three_plus_components_pct = Column(Float)
    vulnerability_score = Column(Float)
    risk_level = Column(String(20))
    data_year = Column(String(4))
    created_at = Column(DateTime, default=datetime.utcnow)


class ZipCodeGeometry(Base):
    """ZIP code geographic data including boundaries and area metrics"""
    __tablename__ = "zip_code_geometry"
    id = Column(Integer, primary_key=True)
    postcode = Column(String(5), unique=True, nullable=False, index=True)
    country_code = Column(String(2))
    lon = Column(Float)
    lat = Column(Float)
    area = Column(Float)  # Area in square meters
    aland20 = Column(Float)  # Land area in square meters
    awater20 = Column(Float)  # Water area in square meters
    geoid20 = Column(String(7))
    zcta5ce20 = Column(String(5))
    geometry = Column(Text)  # GeoJSON geometry
    created_at = Column(DateTime, default=datetime.utcnow)

@asynccontextmanager
async def get_db_session():
    """Get async database session"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


class CensusDBClient:
    """Client for querying cached Census data from database"""
    
    def __init__(self):
        self.logger = logger
    
    async def get_acs_data(self, zip_code: str) -> Optional[Dict[str, Any]]:
        """Get ACS demographics data for a ZIP code from database"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(CensusACSData).where(CensusACSData.zip_code == zip_code)
                )
                acs_record = result.scalar_one_or_none()
                
                if not acs_record:
                    self.logger.warning(f"No ACS data found for ZIP {zip_code}")
                    return None
                
                # Convert to dictionary format expected by enrichment service
                return {
                    "zip_code": acs_record.zip_code,
                    "total_population": acs_record.total_population,
                    "median_household_income": acs_record.median_household_income,
                    "population_below_poverty": acs_record.population_below_poverty,
                    "population_for_poverty_status": acs_record.population_for_poverty_status,
                    "poverty_rate": acs_record.poverty_rate_pct,
                    "bachelors_degree_or_higher_count": acs_record.bachelors_degree_or_higher_count,
                    "population_25_plus_for_education": acs_record.population_25_plus_for_education,
                    "percent_bachelors_plus": acs_record.pct_bachelors_or_higher,
                    "owner_occupied_units": acs_record.owner_occupied_units,
                    "renter_occupied_units": acs_record.renter_occupied_units,
                    "households_no_vehicle": acs_record.households_no_vehicle,
                    "workers_commute_public_transport": 0,  # Not available in DB schema
                    "white_alone_count": acs_record.white_alone_count,
                    "black_alone_count": acs_record.black_alone_count,
                    "hispanic_latino_origin_count": acs_record.hispanic_latino_origin_count,
                    "renter_households_total": acs_record.renter_households_total,
                    "renter_households_rent_over_35pct": acs_record.renter_households_rent_over_35pct,
                    "median_age": 0,  # Not available in DB schema
                    "data_year": acs_record.data_year,
                    "data_source": acs_record.data_source,
                    "created_at": acs_record.created_at.isoformat() if acs_record.created_at else None
                }
        except Exception as e:
            self.logger.error(f"Error fetching ACS data for ZIP {zip_code}: {e}", exc_info=True)
            return None
    
    async def get_zbp_data(self, zip_code: str) -> Optional[Dict[str, Any]]:
        """Get ZIP Business Patterns data for a ZIP code from database"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(ZBPData).where(ZBPData.zip_code == zip_code)
                )
                zbp_record = result.scalar_one_or_none()
                
                if not zbp_record:
                    self.logger.warning(f"No ZBP data found for ZIP {zip_code}")
                    return None
                
                return {
                    "zip_code": zbp_record.zip_code,
                    "ambulatory_health_establishments": zbp_record.ambulatory_health_establishments or 0,
                    "hospital_establishments": zbp_record.hospital_establishments or 0,
                    "pharmacy_establishments": zbp_record.pharmacy_establishments or 0,
                    "grocery_establishments": zbp_record.grocery_establishments or 0,
                    "ambulatory_health_employees": zbp_record.ambulatory_health_employees or 0,
                    "healthcare_access": zbp_record.healthcare_access,
                    "pharmacy_access": zbp_record.pharmacy_access,
                    "food_access": zbp_record.food_access,
                    "data_year": zbp_record.data_year,
                    "created_at": zbp_record.created_at.isoformat() if zbp_record.created_at else None
                }
        except Exception as e:
            self.logger.error(f"Error fetching ZBP data for ZIP {zip_code}: {e}", exc_info=True)
            return None
    
    async def get_county_from_zip(self, zip_code: str) -> Optional[Dict[str, str]]:
        """Get county FIPS codes from ZIP code using database mapping"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(ZipCountyMapping).where(ZipCountyMapping.zip_code == zip_code)
                )
                mapping = result.scalar_one_or_none()
                
                if not mapping:
                    self.logger.warning(f"No county mapping found for ZIP {zip_code}")
                    return None
                
                return {
                    "state_fips": mapping.state_fips,
                    "county_fips": mapping.county_fips,
                    "state_name": mapping.state_name,
                    "county_name": mapping.county_name
                }
        except Exception as e:
            self.logger.error(f"Error fetching county mapping for ZIP {zip_code}: {e}", exc_info=True)
            return None
    
    async def get_sahie_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Get SAHIE health insurance data for a county from database"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(CensusSAHIEData).where(
                        CensusSAHIEData.state_fips == state_fips,
                        CensusSAHIEData.county_fips == county_fips
                    )
                )
                sahie_record = result.scalar_one_or_none()
                
                if not sahie_record:
                    self.logger.warning(f"No SAHIE data found for county {state_fips}-{county_fips}")
                    return None
                
                return {
                    "state_fips": sahie_record.state_fips,
                    "county_fips": sahie_record.county_fips,
                    "county_name": sahie_record.county_name,
                    "insured_count": sahie_record.insured_count,
                    "uninsured_count": sahie_record.uninsured_count,
                    "insured_percentage": sahie_record.insured_percentage,
                    "uninsured_percentage": sahie_record.uninsured_percentage,
                    "data_year": sahie_record.data_year,
                    "created_at": sahie_record.created_at.isoformat() if sahie_record.created_at else None
                }
        except Exception as e:
            self.logger.error(f"Error fetching SAHIE data for county {state_fips}-{county_fips}: {e}", exc_info=True)
            return None
    
    async def get_saipe_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Get SAIPE poverty data for a county from database"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(CensusSAIPEData).where(
                        CensusSAIPEData.state_fips == state_fips,
                        CensusSAIPEData.county_fips == county_fips
                    )
                )
                saipe_record = result.scalar_one_or_none()
                
                if not saipe_record:
                    self.logger.warning(f"No SAIPE data found for county {state_fips}-{county_fips}")
                    return None
                
                return {
                    "state_fips": saipe_record.state_fips,
                    "county_fips": saipe_record.county_fips,
                    "county_name": saipe_record.county_name,
                    "total_poverty_count": saipe_record.total_poverty_count,
                    "poverty_rate_pct": saipe_record.poverty_rate_pct,
                    "children_under_18_poverty_count": saipe_record.children_under_18_poverty_count,
                    "children_5_17_poverty_count": saipe_record.children_5_17_poverty_count,
                    "poverty_universe_count": saipe_record.poverty_universe_count,
                    "median_household_income": saipe_record.median_household_income,
                    "data_year": saipe_record.data_year,
                    "created_at": saipe_record.created_at.isoformat() if saipe_record.created_at else None
                }
        except Exception as e:
            self.logger.error(f"Error fetching SAIPE data for county {state_fips}-{county_fips}: {e}", exc_info=True)
            return None
    
    async def get_cre_data(self, state_fips: str, county_fips: str) -> Optional[Dict[str, Any]]:
        """Get CRE vulnerability data for a county from database"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(CensusCREData).where(
                        CensusCREData.state_fips == state_fips,
                        CensusCREData.county_fips == county_fips
                    )
                )
                cre_record = result.scalar_one_or_none()
                
                if not cre_record:
                    self.logger.warning(f"No CRE data found for county {state_fips}-{county_fips}")
                    return None
                
                return {
                    "state_fips": cre_record.state_fips,
                    "county_fips": cre_record.county_fips,
                    "county_name": cre_record.county_name,
                    "population": cre_record.population,
                    "zero_components_count": cre_record.zero_components_count,
                    "zero_components_pct": cre_record.zero_components_pct,
                    "one_two_components_count": cre_record.one_two_components_count,
                    "one_two_components_pct": cre_record.one_two_components_pct,
                    "three_plus_components_count": cre_record.three_plus_components_count,
                    "three_plus_components_pct": cre_record.three_plus_components_pct,
                    "vulnerability_score": cre_record.vulnerability_score,
                    "risk_level": cre_record.risk_level,
                    "data_year": cre_record.data_year,
                    "created_at": cre_record.created_at.isoformat() if cre_record.created_at else None
                }
        except Exception as e:
            self.logger.error(f"Error fetching CRE data for county {state_fips}-{county_fips}: {e}", exc_info=True)
            return None

    async def get_geographic_data(self, zip_code: str) -> Optional[Dict[str, Any]]:
        """Get geographic data for a ZIP code including area and isolation metrics"""
        try:
            async with get_db_session() as session:
                result = await session.execute(
                    select(ZipCodeGeometry).where(ZipCodeGeometry.postcode == zip_code)
                )
                geo_record = result.scalar_one_or_none()
                
                if not geo_record:
                    self.logger.warning(f"No geographic data found for ZIP {zip_code}")
                    return None
                
                # Calculate area in sq km
                area_sq_km = (geo_record.area or 0) / 1_000_000
                land_area_sq_km = (geo_record.aland20 or 0) / 1_000_000
                water_area_sq_km = (geo_record.awater20 or 0) / 1_000_000
                
                # Calculate water percentage
                total_area = (geo_record.aland20 or 0) + (geo_record.awater20 or 0)
                water_percentage = ((geo_record.awater20 or 0) / total_area * 100) if total_area > 0 else 0
                
                return {
                    "zip_code": geo_record.postcode,
                    "lat": geo_record.lat,
                    "lon": geo_record.lon,
                    "area_sq_meters": geo_record.area,
                    "area_sq_km": area_sq_km,
                    "land_area_sq_km": land_area_sq_km,
                    "water_area_sq_km": water_area_sq_km,
                    "water_percentage": water_percentage,
                    "geoid": geo_record.geoid20,
                    "created_at": geo_record.created_at.isoformat() if geo_record.created_at else None
                }
        except Exception as e:
            self.logger.error(f"Error fetching geographic data for ZIP {zip_code}: {e}", exc_info=True)
            return None

    def calculate_rural_isolation_score(self, population: int, area_sq_km: float) -> Optional[float]:
        """
        Calculate rural isolation score (0-100, higher = more isolated/rural)
        
        Based on population density:
        - Dense urban (>1000/km²) = 0-20
        - Suburban (100-1000/km²) = 20-40  
        - Rural (10-100/km²) = 40-70
        - Very rural (<10/km²) = 70-100
        """
        if not population or population <= 0 or not area_sq_km or area_sq_km <= 0:
            return None
        
        density = population / area_sq_km
        
        if density > 1000:
            score = max(0, 20 - (density - 1000) / 500 * 20)
        elif density > 100:
            score = 20 + (1000 - density) / 900 * 20
        elif density > 10:
            score = 40 + (100 - density) / 90 * 30
        else:
            score = 70 + min(30, (10 - density) / 10 * 30)
        
        return round(score, 1)
