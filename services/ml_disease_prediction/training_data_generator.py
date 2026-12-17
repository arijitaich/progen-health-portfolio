"""
Training Data Generator for Disease Outbreak Prediction

Generates synthetic training data based on:
1. Real environmental data from the database
2. Known epidemiological correlations
3. Historical disease incidence patterns

This compensates for limited outbreak data availability.
"""
import sqlite3
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta
import math

# Scientific literature-based disease-environment correlations
DISEASE_ENV_CORRELATIONS = {
    'respiratory': {
        'name': 'Respiratory Diseases',
        'diseases': ['Influenza', 'COVID-19', 'RSV', 'Pneumonia', 'Bronchitis', 'Asthma'],
        'correlations': {
            # Temperature: Higher risk at extremes (cold increases flu, heat increases pollution)
            'temp_coefficient': -0.35,  # Cold = higher risk
            'temp_optimal': 20,  # Celsius - optimal temp
            'temp_extreme_penalty': 0.02,  # Per degree from optimal
            
            # Humidity: Moderate (40-60%) is optimal, dry air increases transmission
            'humidity_low_risk': 0.3,  # Below 40% increases risk
            'humidity_high_risk': 0.15,  # Above 70% can increase mold risk
            
            # Air Quality: Direct relationship
            'aqi_coefficient': 0.5,  # Higher AQI = higher risk
            'pm25_threshold': 35,  # Above this, significant risk increase
            'ozone_coefficient': 0.3,
            
            # Seasonality: Winter peak for flu, spring for allergies
            'winter_multiplier': 1.8,  # Dec-Feb
            'fall_multiplier': 1.3,  # Sep-Nov
            'spring_multiplier': 1.2,  # Mar-May (allergies)
            'summer_multiplier': 0.7,  # Jun-Aug
            
            # Population density: Higher = higher transmission
            'density_coefficient': 0.15,
            
            # Age: Elderly and young at higher risk
            'elderly_coefficient': 0.25,
            'child_coefficient': 0.15,
        }
    },
    'cardiovascular': {
        'name': 'Cardiovascular Diseases',
        'diseases': ['Heart Attack', 'Stroke', 'Hypertension Crisis', 'Arrhythmia'],
        'correlations': {
            # Temperature extremes trigger CV events
            'temp_cold_risk': 0.4,  # Below 10°C
            'temp_heat_risk': 0.35,  # Above 32°C
            'temp_optimal_range': (15, 25),
            
            # Air pollution directly affects CV risk
            'aqi_coefficient': 0.45,
            'pm25_coefficient': 0.4,  # PM2.5 penetrates lungs → bloodstream
            'no2_coefficient': 0.25,
            
            # Seasonality: Winter peak
            'winter_multiplier': 1.5,
            'summer_multiplier': 1.1,  # Heat waves
            
            # Demographics
            'elderly_coefficient': 0.4,  # Strong age relationship
            'income_inverse_coefficient': 0.2,  # Lower income = higher risk
        }
    },
    'vector_borne': {
        'name': 'Vector-Borne Diseases',
        'diseases': ['West Nile Virus', 'Lyme Disease', 'Zika', 'Dengue', 'Rocky Mountain Spotted Fever'],
        'correlations': {
            # Temperature: Mosquitos/ticks thrive in warmth
            'temp_min_activity': 15,  # Below this, minimal vector activity
            'temp_optimal_low': 20,
            'temp_optimal_high': 32,
            'temp_coefficient': 0.5,  # Warmer = more vectors
            
            # Precipitation: Standing water for mosquito breeding
            'precip_coefficient': 0.4,
            'precip_lag_months': 2,  # Effect is delayed
            'precip_optimal_range': (50, 150),  # mm/month
            
            # Seasonality: Late spring through fall
            'spring_late_multiplier': 1.5,  # May
            'summer_multiplier': 2.0,  # Peak
            'fall_early_multiplier': 1.3,  # Sep
            'winter_multiplier': 0.1,  # Almost none
            
            # Geography: Southern/coastal areas higher risk
            'latitude_coefficient': -0.03,  # Lower latitude = higher risk
            'coastal_multiplier': 1.2,
        }
    },
    'waterborne': {
        'name': 'Waterborne Diseases',
        'diseases': ['Legionnaires', 'Cryptosporidiosis', 'Giardiasis', 'Vibrio', 'Norovirus'],
        'correlations': {
            # Water quality is primary driver
            'violation_coefficient': 0.6,  # Water violations
            'contaminant_coefficient': 0.5,
            
            # Temperature affects pathogen survival
            'temp_warm_risk': 0.3,  # Warmer water = more pathogens
            'temp_threshold': 25,  # Above this, Legionella thrives
            
            # Precipitation: Heavy rain can contaminate water supplies
            'precip_heavy_coefficient': 0.35,
            'precip_threshold': 100,  # mm - heavy rainfall
            
            # Seasonality: Summer peak (swimming, warm water)
            'summer_multiplier': 1.6,
            'fall_multiplier': 1.0,
            'winter_multiplier': 0.6,
            'spring_multiplier': 1.2,
            
            # Infrastructure (proxy: income)
            'infrastructure_coefficient': 0.2,  # Lower income = older pipes
        }
    },
    'gastrointestinal': {
        'name': 'Gastrointestinal Diseases',
        'diseases': ['Salmonella', 'E. coli', 'Campylobacter', 'Hepatitis A', 'Shigella'],
        'correlations': {
            # Temperature: Warm weather increases food-borne risk
            'temp_coefficient': 0.35,  # Warmer = higher risk
            'temp_threshold': 25,
            
            # Humidity: Affects food spoilage
            'humidity_coefficient': 0.2,
            
            # Water quality
            'water_coefficient': 0.3,
            
            # Seasonality: Summer/early fall peak
            'summer_multiplier': 1.7,
            'fall_early_multiplier': 1.4,
            'spring_multiplier': 1.1,
            'winter_multiplier': 0.7,
            
            # Demographics
            'child_coefficient': 0.2,  # Children more susceptible
            'density_coefficient': 0.15,
        }
    }
}


class TrainingDataGenerator:
    """
    Generates training data for disease prediction models.
    
    Uses real environmental data combined with epidemiological models
    to create realistic disease risk patterns.
    """
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.rng = np.random.default_rng(42)  # Reproducible randomness
        
    def _get_seasonal_multiplier(self, month: int, category: str) -> float:
        """Get seasonal multiplier for disease category."""
        correlations = DISEASE_ENV_CORRELATIONS[category]['correlations']
        
        if month in [12, 1, 2]:
            return correlations.get('winter_multiplier', 1.0)
        elif month in [3, 4, 5]:
            return correlations.get('spring_multiplier', 1.0)
        elif month in [6, 7, 8]:
            return correlations.get('summer_multiplier', 1.0)
        else:
            return correlations.get('fall_multiplier', 1.0)
    
    def _calculate_base_risk(self, row: pd.Series, category: str) -> float:
        """
        Calculate base risk score from environmental factors.
        
        Uses epidemiological correlations from scientific literature.
        """
        correlations = DISEASE_ENV_CORRELATIONS[category]['correlations']
        risk = 30.0  # Base risk level (0-100 scale)
        
        # Helper to safely get numeric values
        def safe_get(key, default=0):
            val = row.get(key)
            if val is None or pd.isna(val):
                return default
            return float(val)
        
        # Temperature effects
        temp = safe_get('avg_temp', 15)
        if category == 'respiratory':
            # Cold increases respiratory illness
            if temp < 10:
                risk += (10 - temp) * correlations.get('temp_coefficient', 0) * 10
        elif category == 'cardiovascular':
            # Temperature extremes
            opt_low, opt_high = correlations.get('temp_optimal_range', (15, 25))
            if temp < opt_low:
                risk += (opt_low - temp) * correlations.get('temp_cold_risk', 0) * 5
            elif temp > opt_high:
                risk += (temp - opt_high) * correlations.get('temp_heat_risk', 0) * 5
        elif category == 'vector_borne':
            # Vectors thrive in warmth
            if temp > correlations.get('temp_min_activity', 15):
                risk += (temp - 15) * correlations.get('temp_coefficient', 0) * 3
        elif category in ['waterborne', 'gastrointestinal']:
            # Warmer = more pathogens
            if temp > correlations.get('temp_threshold', 25):
                risk += (temp - 25) * correlations.get('temp_coefficient', 0) * 4
        
        # Precipitation effects
        precip = safe_get('precipitation', 50)
        if category == 'vector_borne':
            # Moderate rain good for mosquitoes
            if 50 < precip < 150:
                risk += precip * correlations.get('precip_coefficient', 0) * 0.1
        elif category == 'waterborne':
            # Heavy rain contaminates water
            if precip > correlations.get('precip_threshold', 100):
                risk += (precip - 100) * correlations.get('precip_heavy_coefficient', 0) * 0.5
        
        # Air Quality effects
        aqi = safe_get('aqi', 50)
        aqi_coef = correlations.get('aqi_coefficient', 0)
        if category in ['respiratory', 'cardiovascular']:
            risk += max(0, aqi - 50) * aqi_coef * 0.3
        
        pm25 = safe_get('pm25', 10)
        if category == 'respiratory' and pm25 > 35:
            risk += (pm25 - 35) * 0.5
        elif category == 'cardiovascular':
            risk += pm25 * correlations.get('pm25_coefficient', 0) * 0.3
        
        # Water quality effects
        if category in ['waterborne', 'gastrointestinal']:
            violations = safe_get('total_violations', 0)
            risk += violations * correlations.get('violation_coefficient', 0) * 5
            contamination = safe_get('contamination_level', 0)
            risk += contamination * correlations.get('contaminant_coefficient', 0) * 3
        
        # Demographic effects
        density = safe_get('population_density', 1000)
        risk += min(density / 1000, 10) * correlations.get('density_coefficient', 0) * 5
        
        elderly = safe_get('pct_65_plus', 15)
        risk += elderly * correlations.get('elderly_coefficient', 0) * 0.5
        
        young = safe_get('pct_under_18', 22)
        risk += young * correlations.get('child_coefficient', 0) * 0.3
        
        # Latitude effects (for vector-borne)
        if category == 'vector_borne':
            lat = safe_get('latitude', 35)
            risk += (45 - lat) * correlations.get('latitude_coefficient', 0) * 10
        
        return risk
    
    def _apply_seasonal_pattern(self, risk: float, month: int, category: str) -> float:
        """Apply seasonal patterns to risk score."""
        multiplier = self._get_seasonal_multiplier(month, category)
        return risk * multiplier
    
    def _add_noise_and_events(self, risk: float, year: int, month: int, 
                              zip_code: str, category: str) -> float:
        """
        Add realistic noise and special events.
        
        Includes:
        - Random variation
        - Pandemic events (COVID-19 in 2020-2021)
        - Regional outbreaks
        """
        # Ensure risk is positive before adding noise
        risk = max(5, risk)
        
        # Random noise (±15%)
        noise = self.rng.normal(0, 0.15 * risk)
        risk += noise
        
        # Ensure still positive
        risk = max(1, risk)
        
        # COVID-19 effect for respiratory (2020-2022)
        if category == 'respiratory' and 2020 <= year <= 2022:
            if year == 2020 and month >= 3:
                risk *= 2.5
            elif year == 2021:
                risk *= 2.0
            elif year == 2022:
                risk *= 1.5
        
        # Flu season intensity varies by year
        if category == 'respiratory' and month in [12, 1, 2]:
            year_factor = 1 + self.rng.normal(0, 0.2)
            risk *= max(0.5, min(1.5, year_factor))
        
        # Regional outbreak simulation (random 5% chance per month)
        if self.rng.random() < 0.05:
            risk *= self.rng.uniform(1.5, 2.5)
        
        return max(0, min(100, risk))
    
    def generate_training_data(self, 
                               start_year: int = 2015,
                               end_year: int = 2024,
                               sample_zip_count: Optional[int] = None,
                               disease_categories: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Generate comprehensive training dataset.
        
        Args:
            start_year: Start year for data
            end_year: End year for data
            sample_zip_count: Number of ZIP codes to sample (None = all)
            disease_categories: Which categories to generate (None = all)
            
        Returns:
            DataFrame with features and target risk scores
        """
        if disease_categories is None:
            disease_categories = list(DISEASE_ENV_CORRELATIONS.keys())
        
        print("=" * 70)
        print("  Generating Disease Prediction Training Data")
        print("=" * 70)
        
        # Get ZIP codes with environmental data
        print("\nLoading environmental data...")
        
        # Get all ZIPs from climate data (has best coverage)
        zip_query = "SELECT DISTINCT zip_code FROM climate_monthly_zip"
        zip_df = pd.read_sql_query(zip_query, self.conn)
        all_zips = zip_df['zip_code'].tolist()
        
        if sample_zip_count and sample_zip_count < len(all_zips):
            selected_zips = self.rng.choice(all_zips, size=sample_zip_count, replace=False)
            print(f"Sampling {sample_zip_count:,} ZIP codes from {len(all_zips):,} total")
        else:
            selected_zips = all_zips
            print(f"Using all {len(all_zips):,} ZIP codes")
        
        # Load census/demographic data
        demo_query = """
            SELECT acs.zip_code, 
                   acs.total_population as population,
                   acs.median_household_income as median_income,
                   acs.poverty_rate_pct as poverty_rate,
                   zcm.state_name as state,
                   zcm.county_name as county
            FROM census_acs_data acs
            LEFT JOIN zip_county_mapping zcm ON acs.zip_code = zcm.zip_code
            WHERE acs.zip_code IN ({})
        """.format(','.join('?' * len(selected_zips)))
        
        geo_df = pd.read_sql_query(demo_query, self.conn, params=list(selected_zips))
        print(f"Loaded demographic data for {len(geo_df):,} ZIPs")
        
        # Set defaults for missing demographic data
        if len(geo_df) == 0:
            geo_df = pd.DataFrame({'zip_code': selected_zips})
        
        for col, default in [('population', 25000), ('median_income', 60000), 
                             ('poverty_rate', 12)]:
            if col not in geo_df.columns:
                geo_df[col] = default
            else:
                geo_df[col] = geo_df[col].fillna(default)
        
        # Generate data for each year-month-zip-category combination
        all_records = []
        
        for year in range(start_year, end_year + 1):
            print(f"\nProcessing year {year}...")
            
            for month in range(1, 13):
                # Get climate data for this month
                climate_query = """
                    SELECT zip_code, 
                           AVG(temperature_avg) as avg_temp,
                           SUM(precipitation) as precipitation,
                           AVG(heating_degree_days) as hdd,
                           AVG(cooling_degree_days) as cdd
                    FROM climate_monthly_zip
                    WHERE year = ? AND month = ? AND zip_code IN ({})
                    GROUP BY zip_code
                """.format(','.join('?' * len(selected_zips)))
                
                climate_df = pd.read_sql_query(
                    climate_query, self.conn, 
                    params=[year, month] + list(selected_zips)
                )
                
                # Get air quality data
                air_query = """
                    SELECT zip_code,
                           AVG(avg_aqi) as aqi,
                           AVG(pm25_avg) as pm25,
                           AVG(ozone_avg) as ozone,
                           AVG(no2_avg) as no2,
                           SUM(days_unhealthy + days_very_unhealthy + days_hazardous) as unhealthy_days
                    FROM air_quality_monthly
                    WHERE year = ? AND month = ? AND zip_code IN ({})
                    GROUP BY zip_code
                """.format(','.join('?' * len(selected_zips)))
                
                air_df = pd.read_sql_query(
                    air_query, self.conn,
                    params=[year, month] + list(selected_zips)
                )
                
                # Merge all data
                month_df = geo_df.copy()
                month_df['year'] = year
                month_df['month'] = month
                
                if len(climate_df) > 0:
                    month_df = month_df.merge(climate_df, on='zip_code', how='left')
                
                if len(air_df) > 0:
                    month_df = month_df.merge(air_df, on='zip_code', how='left')
                
                # Generate risk scores for each disease category
                for category in disease_categories:
                    cat_df = month_df.copy()
                    cat_df['disease_category'] = category
                    
                    # Calculate risk scores
                    risk_scores = []
                    for _, row in cat_df.iterrows():
                        base_risk = self._calculate_base_risk(row, category)
                        seasonal_risk = self._apply_seasonal_pattern(base_risk, month, category)
                        final_risk = self._add_noise_and_events(
                            seasonal_risk, year, month, row['zip_code'], category
                        )
                        risk_scores.append(final_risk)
                    
                    cat_df['risk_score'] = risk_scores
                    all_records.append(cat_df)
        
        # Combine all records
        result_df = pd.concat(all_records, ignore_index=True)
        
        # Add derived features
        result_df['quarter'] = (result_df['month'] - 1) // 3 + 1
        result_df['month_sin'] = np.sin(2 * np.pi * result_df['month'] / 12)
        result_df['month_cos'] = np.cos(2 * np.pi * result_df['month'] / 12)
        
        # Calculate population density if not present
        if 'population_density' not in result_df.columns and 'population' in result_df.columns:
            # Estimate area from ZIP (rough)
            result_df['population_density'] = result_df['population'] / 50  # Approx 50 sq mi avg
        
        # Risk category
        def categorize(score):
            if score < 25:
                return 'Low'
            elif score < 50:
                return 'Medium'
            elif score < 75:
                return 'High'
            else:
                return 'Critical'
        
        result_df['risk_category'] = result_df['risk_score'].apply(categorize)
        
        print(f"\n{'='*70}")
        print(f"  Training Data Generation Complete")
        print(f"{'='*70}")
        print(f"\nTotal records: {len(result_df):,}")
        print(f"ZIP codes: {result_df['zip_code'].nunique():,}")
        print(f"Years: {start_year} - {end_year}")
        print(f"Disease categories: {', '.join(disease_categories)}")
        
        print("\nRisk Distribution:")
        print(result_df.groupby('risk_category').size())
        
        print("\nRisk by Category:")
        print(result_df.groupby('disease_category')['risk_score'].agg(['mean', 'std', 'min', 'max']))
        
        return result_df
    
    def get_real_outbreak_data(self) -> pd.DataFrame:
        """
        Get any real outbreak data from the database to supplement synthetic data.
        """
        query = """
            SELECT * FROM outbreak_data
        """
        try:
            df = pd.read_sql_query(query, self.conn)
            return df
        except:
            return pd.DataFrame()
    
    def close(self):
        """Close database connection."""
        self.conn.close()


def main():
    """Generate training data for disease prediction."""
    import sys
    import os
    
    # Database path
    db_path = os.path.join(os.path.dirname(__file__), '..', '..', 'insurer-platform', 'progen_adherence.db')
    db_path = os.path.abspath(db_path)
    
    print(f"Database: {db_path}")
    
    generator = TrainingDataGenerator(db_path)
    
    # Generate training data (sample for testing)
    training_data = generator.generate_training_data(
        start_year=2020,
        end_year=2024,
        sample_zip_count=1000,  # Start with 1000 ZIPs for faster testing
        disease_categories=['respiratory', 'cardiovascular', 'vector_borne']
    )
    
    # Save to CSV
    output_path = os.path.join(os.path.dirname(__file__), 'training_data.csv')
    training_data.to_csv(output_path, index=False)
    print(f"\nTraining data saved to: {output_path}")
    
    generator.close()
    
    return training_data


if __name__ == "__main__":
    main()
