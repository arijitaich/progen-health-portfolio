"""
Feature Engineering for Disease Prediction
Extracts predictive features from environmental, demographic, and temporal data
"""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import math

DB_PATH = str(Path(__file__).resolve().parents[2] / "insurer-platform/progen_adherence.db")


class FeatureEngineer:
    """
    Creates ML-ready features from environmental and demographic data.
    
    Features are designed based on epidemiological research showing correlations between:
    - Temperature → Respiratory infections, cardiovascular events, vector-borne diseases
    - Air Quality → Asthma, COPD, cardiovascular, all-cause mortality
    - Water Quality → GI infections, Legionnaires' disease
    - Humidity → Flu transmission, mold-related respiratory issues
    - Demographics → Disease susceptibility based on age, income, healthcare access
    """
    
    # Disease categories and their environmental risk factors
    DISEASE_RISK_FACTORS = {
        'respiratory': {
            'diseases': ['asthma', 'copd', 'bronchitis', 'pneumonia', 'flu', 'rsv', 'covid'],
            'env_factors': ['pm25', 'ozone', 'temperature', 'humidity', 'aqi'],
            'lag_months': [0, 1, 2],  # Current and past 2 months matter
            'seasonality': 'winter_peak'
        },
        'cardiovascular': {
            'diseases': ['heart_attack', 'stroke', 'hypertension_crisis'],
            'env_factors': ['temperature', 'pm25', 'aqi', 'temperature_variance'],
            'lag_months': [0, 1],
            'seasonality': 'winter_peak'
        },
        'vector_borne': {
            'diseases': ['west_nile', 'lyme', 'zika', 'dengue', 'malaria'],
            'env_factors': ['temperature', 'precipitation', 'humidity', 'standing_water'],
            'lag_months': [1, 2, 3],  # Vector breeding takes time
            'seasonality': 'summer_peak'
        },
        'waterborne': {
            'diseases': ['giardia', 'cryptosporidium', 'legionnaires', 'e_coli', 'cholera'],
            'env_factors': ['water_quality', 'precipitation', 'temperature', 'flooding'],
            'lag_months': [0, 1],
            'seasonality': 'summer_peak'
        },
        'gastrointestinal': {
            'diseases': ['norovirus', 'salmonella', 'campylobacter', 'rotavirus'],
            'env_factors': ['temperature', 'precipitation', 'water_quality'],
            'lag_months': [0, 1],
            'seasonality': 'mixed'
        }
    }
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.conn = None
        
    def connect(self):
        self.conn = sqlite3.connect(self.db_path)
        
    def close(self):
        if self.conn:
            self.conn.close()
            
    def get_climate_features(self, zip_code: str, year: int, month: int, 
                              lag_months: List[int] = [0, 1, 2, 3]) -> Dict:
        """
        Extract climate features with temporal lags.
        
        Returns features like:
        - temp_avg_lag0, temp_avg_lag1, temp_avg_lag2
        - precip_total_lag0, precip_total_lag1
        - temp_variance (recent variability)
        - temp_trend (warming/cooling)
        - extreme_cold_days, extreme_heat_days
        """
        features = {}
        cur = self.conn.cursor()
        
        temps = []
        precips = []
        
        for lag in lag_months:
            # Calculate lagged date
            lag_year = year
            lag_month = month - lag
            while lag_month <= 0:
                lag_month += 12
                lag_year -= 1
            
            cur.execute("""
                SELECT temperature_avg, precipitation, heating_degree_days, cooling_degree_days
                FROM climate_monthly_zip
                WHERE zip_code = ? AND year = ? AND month = ?
            """, (zip_code, lag_year, lag_month))
            
            row = cur.fetchone()
            if row:
                temp, precip, hdd, cdd = row
                features[f'temp_avg_lag{lag}'] = temp
                features[f'precip_lag{lag}'] = precip or 0
                features[f'hdd_lag{lag}'] = hdd or 0
                features[f'cdd_lag{lag}'] = cdd or 0
                temps.append(temp if temp else 0)
                precips.append(precip if precip else 0)
            else:
                features[f'temp_avg_lag{lag}'] = None
                features[f'precip_lag{lag}'] = None
                features[f'hdd_lag{lag}'] = None
                features[f'cdd_lag{lag}'] = None
        
        # Derived features
        if temps and len(temps) >= 2:
            features['temp_variance_3mo'] = np.var(temps[:3]) if len(temps) >= 3 else np.var(temps)
            features['temp_trend'] = temps[0] - temps[-1]  # Positive = warming
            features['temp_range_3mo'] = max(temps[:3]) - min(temps[:3]) if len(temps) >= 3 else 0
        
        if precips:
            features['precip_total_3mo'] = sum(precips[:3])
            features['precip_variance'] = np.var(precips) if len(precips) > 1 else 0
            
        # Seasonal indicators
        features['is_winter'] = 1 if month in [12, 1, 2] else 0
        features['is_summer'] = 1 if month in [6, 7, 8] else 0
        features['is_spring'] = 1 if month in [3, 4, 5] else 0
        features['is_fall'] = 1 if month in [9, 10, 11] else 0
        
        # Cyclical encoding of month (better for ML)
        features['month_sin'] = np.sin(2 * np.pi * month / 12)
        features['month_cos'] = np.cos(2 * np.pi * month / 12)
        
        return features
    
    def get_air_quality_features(self, zip_code: str, year: int, month: int,
                                   lag_months: List[int] = [0, 1, 2]) -> Dict:
        """
        Extract air quality features with temporal lags.
        
        Key features:
        - AQI average, max (current and lagged)
        - PM2.5 levels (most predictive for respiratory)
        - Ozone levels (respiratory irritant)
        - Days in unhealthy categories
        - Cumulative exposure (rolling sum)
        """
        features = {}
        cur = self.conn.cursor()
        
        aqi_values = []
        pm25_values = []
        
        for lag in lag_months:
            lag_year = year
            lag_month = month - lag
            while lag_month <= 0:
                lag_month += 12
                lag_year -= 1
            
            cur.execute("""
                SELECT avg_aqi, max_aqi, pm25_avg, ozone_avg, no2_avg,
                       days_good, days_moderate, days_unhealthy_sensitive, 
                       days_unhealthy, days_very_unhealthy, days_hazardous
                FROM air_quality_monthly
                WHERE zip_code = ? AND year = ? AND month = ?
            """, (zip_code, lag_year, lag_month))
            
            row = cur.fetchone()
            if row:
                avg_aqi, max_aqi, pm25, ozone, no2, d_good, d_mod, d_us, d_u, d_vu, d_haz = row
                
                features[f'aqi_avg_lag{lag}'] = avg_aqi
                features[f'aqi_max_lag{lag}'] = max_aqi
                features[f'pm25_avg_lag{lag}'] = pm25
                features[f'ozone_avg_lag{lag}'] = ozone
                features[f'no2_avg_lag{lag}'] = no2
                features[f'unhealthy_days_lag{lag}'] = (d_us or 0) + (d_u or 0) + (d_vu or 0) + (d_haz or 0)
                
                if avg_aqi: aqi_values.append(avg_aqi)
                if pm25: pm25_values.append(pm25)
            else:
                for feat in ['aqi_avg', 'aqi_max', 'pm25_avg', 'ozone_avg', 'no2_avg', 'unhealthy_days']:
                    features[f'{feat}_lag{lag}'] = None
        
        # Derived features
        if aqi_values:
            features['aqi_avg_3mo'] = np.mean(aqi_values)
            features['aqi_max_3mo'] = max(aqi_values)
            features['aqi_trend'] = aqi_values[0] - aqi_values[-1] if len(aqi_values) > 1 else 0
            
        if pm25_values:
            features['pm25_avg_3mo'] = np.mean(pm25_values)
            features['pm25_exposure_cumulative'] = sum(pm25_values)
            
        return features
    
    def get_water_quality_features(self, zip_code: str) -> Dict:
        """
        Extract water quality features.
        
        Key features:
        - Contaminant levels (lead, nitrates, bacteria)
        - Violation counts
        - System size and type
        - Historical violation patterns
        """
        features = {}
        cur = self.conn.cursor()
        
        cur.execute("""
            SELECT total_violations, health_violations, monitoring_violations,
                   max_contaminant_level, systems_count, population_served
            FROM water_quality_zip_summary
            WHERE zip_code = ?
        """, (zip_code,))
        
        row = cur.fetchone()
        if row:
            features['water_total_violations'] = row[0] or 0
            features['water_health_violations'] = row[1] or 0
            features['water_monitoring_violations'] = row[2] or 0
            features['water_max_contaminant'] = row[3] or 0
            features['water_systems_count'] = row[4] or 0
            features['water_pop_served'] = row[5] or 0
            
            # Derived
            if row[4] and row[4] > 0:
                features['water_violations_per_system'] = (row[0] or 0) / row[4]
            else:
                features['water_violations_per_system'] = 0
        else:
            features['water_total_violations'] = 0
            features['water_health_violations'] = 0
            features['water_monitoring_violations'] = 0
            features['water_max_contaminant'] = 0
            features['water_systems_count'] = 0
            features['water_pop_served'] = 0
            features['water_violations_per_system'] = 0
            
        return features
    
    def get_demographic_features(self, zip_code: str) -> Dict:
        """
        Extract demographic features that affect disease susceptibility.
        
        Key features:
        - Age distribution (elderly = more vulnerable)
        - Income levels (poverty affects healthcare access)
        - Insurance coverage rates
        - Population density
        - Housing characteristics
        """
        features = {}
        cur = self.conn.cursor()
        
        # Census ACS data
        cur.execute("""
            SELECT total_population, median_age, median_household_income,
                   poverty_rate, unemployment_rate, bachelors_or_higher,
                   health_insurance_coverage
            FROM census_acs_data
            WHERE zip_code = ?
        """, (zip_code,))
        
        row = cur.fetchone()
        if row:
            features['population'] = row[0] or 0
            features['median_age'] = row[1] or 35
            features['median_income'] = row[2] or 50000
            features['poverty_rate'] = row[3] or 10
            features['unemployment_rate'] = row[4] or 5
            features['education_bachelors_plus'] = row[5] or 30
            features['insurance_coverage'] = row[6] or 90
            
            # Vulnerability indicators
            features['elderly_vulnerability'] = 1 if (row[1] or 0) > 45 else 0
            features['poverty_vulnerability'] = 1 if (row[3] or 0) > 15 else 0
            features['low_insurance_vulnerability'] = 1 if (row[6] or 100) < 85 else 0
        else:
            # Default values
            features['population'] = 10000
            features['median_age'] = 35
            features['median_income'] = 50000
            features['poverty_rate'] = 10
            features['unemployment_rate'] = 5
            features['education_bachelors_plus'] = 30
            features['insurance_coverage'] = 90
            features['elderly_vulnerability'] = 0
            features['poverty_vulnerability'] = 0
            features['low_insurance_vulnerability'] = 0
            
        # Get geometry for density
        cur.execute("SELECT area FROM zip_code_geometry WHERE postcode = ?", (zip_code,))
        area_row = cur.fetchone()
        if area_row and area_row[0]:
            features['population_density'] = features['population'] / (area_row[0] + 0.01)
        else:
            features['population_density'] = features['population'] / 100  # Default
            
        return features
    
    def get_geographic_features(self, zip_code: str) -> Dict:
        """
        Extract geographic features including neighboring ZIP influence.
        """
        features = {}
        cur = self.conn.cursor()
        
        # Get lat/lon
        cur.execute("SELECT lat, lon FROM zip_code_geometry WHERE postcode = ?", (zip_code,))
        row = cur.fetchone()
        if row:
            features['latitude'] = row[0]
            features['longitude'] = row[1]
            
            # Regional indicators (simplified)
            features['is_northeast'] = 1 if row[1] > -80 and row[0] > 37 else 0
            features['is_southeast'] = 1 if row[1] > -90 and row[0] < 37 else 0
            features['is_midwest'] = 1 if -100 < row[1] < -80 and row[0] > 35 else 0
            features['is_southwest'] = 1 if row[1] < -100 and row[0] < 37 else 0
            features['is_west'] = 1 if row[1] < -110 else 0
            
            # Coastal indicator (simplified)
            features['near_coast'] = 1 if (row[1] > -75 or row[1] < -120 or row[0] > 47 or row[0] < 26) else 0
        else:
            features['latitude'] = 39
            features['longitude'] = -98
            features['is_northeast'] = 0
            features['is_southeast'] = 0
            features['is_midwest'] = 0
            features['is_southwest'] = 0
            features['is_west'] = 0
            features['near_coast'] = 0
            
        return features
    
    def get_historical_outbreak_features(self, zip_code: str, year: int, month: int,
                                          disease_category: str = None) -> Dict:
        """
        Extract historical outbreak patterns for the ZIP code.
        
        Key features:
        - Same month last year (seasonality)
        - Rolling 12-month average
        - Recent trend
        - Historical max for this season
        """
        features = {}
        cur = self.conn.cursor()
        
        # Get state/county for this ZIP (outbreak data might be at county level)
        cur.execute("SELECT state_fips, county_fips FROM zip_county_mapping WHERE zip_code = ?", (zip_code,))
        mapping = cur.fetchone()
        
        # Same month last year
        cur.execute("""
            SELECT SUM(case_count) FROM outbreak_monthly_data
            WHERE zip_code = ? AND year = ? AND month = ?
        """, (zip_code, year - 1, month))
        same_month_last_year = cur.fetchone()[0] or 0
        features['outbreak_same_month_last_year'] = same_month_last_year
        
        # Rolling 12-month history
        cur.execute("""
            SELECT AVG(case_count), MAX(case_count), SUM(case_count)
            FROM outbreak_monthly_data
            WHERE zip_code = ? AND (year * 12 + month) BETWEEN ? AND ?
        """, (zip_code, (year - 1) * 12 + month, year * 12 + month - 1))
        
        row = cur.fetchone()
        features['outbreak_avg_12mo'] = row[0] or 0
        features['outbreak_max_12mo'] = row[1] or 0
        features['outbreak_total_12mo'] = row[2] or 0
        
        return features
    
    def build_feature_vector(self, zip_code: str, year: int, month: int,
                              disease_category: str = 'respiratory') -> Dict:
        """
        Build complete feature vector for a ZIP-month combination.
        
        Returns a dictionary with all features needed for prediction.
        """
        features = {
            'zip_code': zip_code,
            'year': year,
            'month': month,
            'disease_category': disease_category
        }
        
        # Get all feature groups
        features.update(self.get_climate_features(zip_code, year, month))
        features.update(self.get_air_quality_features(zip_code, year, month))
        features.update(self.get_water_quality_features(zip_code))
        features.update(self.get_demographic_features(zip_code))
        features.update(self.get_geographic_features(zip_code))
        features.update(self.get_historical_outbreak_features(zip_code, year, month, disease_category))
        
        return features
    
    def build_training_dataset(self, zip_codes: List[str] = None, 
                                years: List[int] = None,
                                disease_category: str = 'respiratory') -> pd.DataFrame:
        """
        Build complete training dataset for ML model.
        
        Args:
            zip_codes: List of ZIP codes (None = all)
            years: List of years (None = all available)
            disease_category: Category of disease to predict
            
        Returns:
            DataFrame with features and target variable
        """
        self.connect()
        cur = self.conn.cursor()
        
        # Get ZIP codes
        if zip_codes is None:
            cur.execute("SELECT DISTINCT zip_code FROM climate_monthly_zip LIMIT 1000")  # Sample for speed
            zip_codes = [r[0] for r in cur.fetchall()]
        
        # Get years
        if years is None:
            years = list(range(2015, 2025))
        
        print(f"Building training data for {len(zip_codes)} ZIPs, {len(years)} years...")
        
        records = []
        total = len(zip_codes) * len(years) * 12
        processed = 0
        
        for zip_code in zip_codes:
            for year in years:
                for month in range(1, 13):
                    features = self.build_feature_vector(zip_code, year, month, disease_category)
                    records.append(features)
                    
                    processed += 1
                    if processed % 10000 == 0:
                        print(f"  Processed {processed:,}/{total:,} ({processed/total*100:.1f}%)")
        
        self.close()
        
        df = pd.DataFrame(records)
        print(f"Dataset shape: {df.shape}")
        return df


if __name__ == "__main__":
    # Test feature extraction
    fe = FeatureEngineer()
    fe.connect()
    
    # Test for NYC ZIP
    features = fe.build_feature_vector('10001', 2023, 6, 'respiratory')
    print("\nSample features for ZIP 10001, June 2023:")
    for k, v in sorted(features.items()):
        if v is not None:
            print(f"  {k}: {v}")
    
    fe.close()
