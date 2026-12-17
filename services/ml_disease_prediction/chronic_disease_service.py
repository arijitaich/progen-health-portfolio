"""
Chronic Disease Risk Prediction Service

Predicts prevalence/risk for major insurance cost drivers:
- Diabetes
- Heart Disease  
- Cancer
- COPD/Respiratory
- Mental Health (Depression, Anxiety)
- Stroke
- Kidney Disease
- Obesity

Uses environmental + demographic factors that are scientifically correlated:
- Air quality → Respiratory, Heart Disease, Cancer
- Poverty → All chronic conditions
- Education → Health outcomes
- Water quality → Kidney disease
- Climate → Respiratory conditions
"""

import sqlite3
import os
import sys
import json
import requests
import pandas as pd
import numpy as np
from datetime import datetime
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import joblib
from pathlib import Path

# ML imports
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler

try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False

# Database path
DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'insurer-platform', 'progen_adherence.db'
)

MODELS_DIR = Path(__file__).parent / 'trained_models' / 'chronic'
MODELS_DIR.mkdir(parents=True, exist_ok=True)


# CDC PLACES data provides county/ZIP level chronic disease prevalence
# https://www.cdc.gov/places/
CDC_PLACES_API = "https://data.cdc.gov/resource/swc5-untb.json"

# Chronic diseases we'll predict with their CDC PLACES measure IDs
CHRONIC_DISEASES = {
    'diabetes': {
        'name': 'Diabetes',
        'places_measure': 'DIABETES',
        'cost_per_year': '$10,000-$20,000',
        'affected_americans': '37M',
        'risk_factors': ['obesity', 'poverty', 'education', 'age']
    },
    'heart_disease': {
        'name': 'Coronary Heart Disease',
        'places_measure': 'CHD',
        'cost_per_year': '$20,000-$100,000+',
        'affected_americans': '20M',
        'risk_factors': ['air_quality', 'obesity', 'poverty', 'smoking']
    },
    'cancer': {
        'name': 'Cancer (All Sites)',
        'places_measure': 'CANCER',
        'cost_per_year': '$50,000-$500,000+',
        'affected_americans': '18M',
        'risk_factors': ['air_quality', 'water_quality', 'poverty', 'age']
    },
    'copd': {
        'name': 'COPD',
        'places_measure': 'COPD',
        'cost_per_year': '$5,000-$30,000',
        'affected_americans': '16M',
        'risk_factors': ['air_quality', 'smoking', 'poverty']
    },
    'depression': {
        'name': 'Depression',
        'places_measure': 'DEPRESSION',
        'cost_per_year': '$5,000-$50,000',
        'affected_americans': '21M',
        'risk_factors': ['poverty', 'education', 'unemployment']
    },
    'stroke': {
        'name': 'Stroke',
        'places_measure': 'STROKE',
        'cost_per_year': '$50,000-$200,000+',
        'affected_americans': '7M',
        'risk_factors': ['air_quality', 'obesity', 'poverty', 'age']
    },
    'kidney_disease': {
        'name': 'Chronic Kidney Disease',
        'places_measure': 'KIDNEY',
        'cost_per_year': '$50,000-$100,000',
        'affected_americans': '37M',
        'risk_factors': ['water_quality', 'diabetes', 'poverty']
    },
    'obesity': {
        'name': 'Obesity',
        'places_measure': 'OBESITY',
        'cost_per_year': '$10,000-$50,000',
        'affected_americans': '100M+',
        'risk_factors': ['poverty', 'education', 'food_access']
    },
    'asthma': {
        'name': 'Asthma',
        'places_measure': 'CASTHMA',
        'cost_per_year': '$3,000-$15,000',
        'affected_americans': '25M',
        'risk_factors': ['air_quality', 'poverty', 'housing']
    },
    'hypertension': {
        'name': 'High Blood Pressure',
        'places_measure': 'BPHIGH',
        'cost_per_year': '$2,000-$5,000',
        'affected_americans': '116M',
        'risk_factors': ['obesity', 'poverty', 'age', 'stress']
    }
}


@dataclass
class ChronicDiseaseEstimate:
    """Chronic disease prevalence estimate for a ZIP code"""
    disease: str
    disease_name: str
    zip_code: str
    prevalence_pct: float  # Percentage of population affected
    estimated_cases: int
    population: int
    cost_per_case: str
    estimated_annual_cost: float
    risk_level: str
    risk_factors: Dict[str, float]
    confidence: str


class ChronicDiseaseService:
    """Service for predicting chronic disease prevalence"""
    
    # Risk thresholds (prevalence %) - based on national averages
    RISK_THRESHOLDS = {
        'diabetes': {'low': 8, 'moderate': 12, 'high': 16},
        'heart_disease': {'low': 4, 'moderate': 7, 'high': 10},
        'cancer': {'low': 5, 'moderate': 7, 'high': 10},
        'copd': {'low': 5, 'moderate': 8, 'high': 12},
        'depression': {'low': 15, 'moderate': 22, 'high': 28},
        'stroke': {'low': 2, 'moderate': 4, 'high': 6},
        'kidney_disease': {'low': 2, 'moderate': 4, 'high': 6},
        'obesity': {'low': 28, 'moderate': 35, 'high': 42},
        'asthma': {'low': 8, 'moderate': 11, 'high': 14},
        'hypertension': {'low': 28, 'moderate': 35, 'high': 42},
    }
    
    # Average costs for estimation
    AVG_COSTS = {
        'diabetes': 15000,
        'heart_disease': 50000,
        'cancer': 150000,
        'copd': 15000,
        'depression': 10000,
        'stroke': 100000,
        'kidney_disease': 75000,
        'obesity': 20000,
        'asthma': 5000,
        'hypertension': 3500,
    }
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.models = {}
        self.scalers = {}
        self._load_models()
    
    def _load_models(self):
        """Load trained chronic disease models"""
        for disease in CHRONIC_DISEASES.keys():
            model_path = MODELS_DIR / f'{disease}_model.pkl'
            if model_path.exists():
                try:
                    data = joblib.load(model_path)
                    self.models[disease] = data['model']
                    self.scalers[disease] = data.get('scaler')
                    print(f"[Chronic] Loaded model: {disease}")
                except Exception as e:
                    print(f"[Chronic] Error loading {disease}: {e}")
        
        if self.models:
            print(f"[Chronic] Loaded {len(self.models)} chronic disease models")
    
    def get_environmental_features(self, zip_code: str) -> Optional[Dict]:
        """Get environmental and demographic features for a ZIP"""
        conn = sqlite3.connect(self.db_path)
        
        features = {}
        
        # Get census/demographic data
        census_query = '''
            SELECT 
                total_population,
                median_household_income,
                poverty_rate_pct,
                pct_bachelors_or_higher,
                pct_rent_burdened_renters,
                pct_owner_occupied
            FROM census_acs_data
            WHERE zip_code = ?
        '''
        census_df = pd.read_sql_query(census_query, conn, params=[zip_code])
        
        if len(census_df) == 0:
            conn.close()
            return None
        
        features['population'] = census_df.iloc[0]['total_population'] or 0
        features['median_income'] = census_df.iloc[0]['median_household_income'] or 50000
        features['poverty_rate'] = census_df.iloc[0]['poverty_rate_pct'] or 10
        features['education_rate'] = census_df.iloc[0]['pct_bachelors_or_higher'] or 30
        features['renter_rate'] = 100 - (census_df.iloc[0]['pct_owner_occupied'] or 50)
        
        # Get air quality data (annual averages)
        air_query = '''
            SELECT 
                AVG(avg_aqi) as avg_aqi,
                AVG(pm25_avg) as pm25_avg,
                AVG(ozone_avg) as ozone_avg,
                AVG(no2_avg) as no2_avg,
                SUM(days_unhealthy) as unhealthy_days,
                SUM(days_very_unhealthy) as very_unhealthy_days
            FROM air_quality_monthly
            WHERE zip_code = ?
            GROUP BY zip_code
        '''
        air_df = pd.read_sql_query(air_query, conn, params=[zip_code])
        
        if len(air_df) > 0:
            features['avg_aqi'] = air_df.iloc[0]['avg_aqi'] or 50
            features['pm25_avg'] = air_df.iloc[0]['pm25_avg'] or 10
            features['ozone_avg'] = air_df.iloc[0]['ozone_avg'] or 0.03
            features['no2_avg'] = air_df.iloc[0]['no2_avg'] or 10
            features['unhealthy_air_days'] = air_df.iloc[0]['unhealthy_days'] or 0
        else:
            features['avg_aqi'] = 50
            features['pm25_avg'] = 10
            features['ozone_avg'] = 0.03
            features['no2_avg'] = 10
            features['unhealthy_air_days'] = 0
        
        # Get water quality data
        water_query = '''
            SELECT 
                total_stations,
                nearest_station_km
            FROM water_quality_zip_summary
            WHERE zip_code = ?
        '''
        water_df = pd.read_sql_query(water_query, conn, params=[zip_code])
        
        if len(water_df) > 0 and water_df.iloc[0]['total_stations'] is not None:
            # Use station count as proxy for water monitoring
            features['water_stations'] = water_df.iloc[0]['total_stations'] or 0
            features['water_violations'] = 0  # No violation data available
            features['water_contaminants'] = 0
        else:
            features['water_stations'] = 0
            features['water_violations'] = 0
            features['water_contaminants'] = 0
        
        # Get climate data (annual averages)
        climate_query = '''
            SELECT 
                AVG(temperature_avg) as avg_temp,
                SUM(precipitation) as annual_precip,
                SUM(heating_degree_days) as hdd,
                SUM(cooling_degree_days) as cdd
            FROM climate_monthly_zip
            WHERE zip_code = ?
            GROUP BY zip_code
        '''
        climate_df = pd.read_sql_query(climate_query, conn, params=[zip_code])
        
        if len(climate_df) > 0:
            features['avg_temperature'] = climate_df.iloc[0]['avg_temp'] or 55
            features['annual_precipitation'] = climate_df.iloc[0]['annual_precip'] or 40
            features['heating_degree_days'] = climate_df.iloc[0]['hdd'] or 4000
            features['cooling_degree_days'] = climate_df.iloc[0]['cdd'] or 1000
        else:
            features['avg_temperature'] = 55
            features['annual_precipitation'] = 40
            features['heating_degree_days'] = 4000
            features['cooling_degree_days'] = 1000
        
        conn.close()
        return features
    
    def calculate_risk_factors(self, features: Dict, disease: str) -> Dict[str, float]:
        """Calculate individual risk factor contributions"""
        risk_factors = {}
        
        # Poverty impact (strong correlation with all chronic diseases)
        poverty = features.get('poverty_rate', 10)
        risk_factors['poverty'] = min(2.0, 1.0 + (poverty - 10) / 20)
        
        # Education impact (inverse correlation)
        education = features.get('education_rate', 30)
        risk_factors['education'] = max(0.5, 1.0 - (education - 30) / 50)
        
        # Income impact
        income = features.get('median_income', 50000)
        risk_factors['income'] = max(0.6, min(1.5, 60000 / max(income, 20000)))
        
        # Air quality impact (especially for respiratory, heart, cancer)
        aqi = features.get('avg_aqi', 50)
        pm25 = features.get('pm25_avg', 10)
        
        if disease in ['copd', 'asthma', 'heart_disease', 'cancer', 'stroke']:
            risk_factors['air_quality'] = min(2.0, 1.0 + (aqi - 50) / 50 + (pm25 - 12) / 20)
        else:
            risk_factors['air_quality'] = 1.0
        
        # Water quality impact (kidney disease)
        if disease == 'kidney_disease':
            violations = features.get('water_violations', 0)
            risk_factors['water_quality'] = min(1.5, 1.0 + violations / 10)
        else:
            risk_factors['water_quality'] = 1.0
        
        # Housing density (mental health, respiratory)
        renter_rate = features.get('renter_rate', 35)
        if disease in ['depression', 'asthma']:
            risk_factors['housing'] = min(1.3, 1.0 + (renter_rate - 35) / 50)
        else:
            risk_factors['housing'] = 1.0
        
        # Combined risk score
        risk_factors['combined'] = (
            risk_factors['poverty'] * 0.25 +
            risk_factors['education'] * 0.15 +
            risk_factors['income'] * 0.20 +
            risk_factors['air_quality'] * 0.20 +
            risk_factors['water_quality'] * 0.10 +
            risk_factors['housing'] * 0.10
        )
        
        return risk_factors
    
    def get_baseline_prevalence(self, disease: str) -> float:
        """Get national baseline prevalence for a disease"""
        # National prevalence rates (CDC data)
        baselines = {
            'diabetes': 11.3,  # 11.3% of US adults
            'heart_disease': 6.0,  # 6% coronary heart disease
            'cancer': 5.8,  # ~5.8% living with cancer
            'copd': 6.4,  # 6.4% of adults
            'depression': 18.4,  # 18.4% have depression
            'stroke': 3.0,  # 3% have had stroke
            'kidney_disease': 15.0,  # 15% have CKD (many undiagnosed)
            'obesity': 41.9,  # 41.9% obesity rate
            'asthma': 7.7,  # 7.7% current asthma
            'hypertension': 47.0,  # 47% have hypertension
        }
        return baselines.get(disease, 10.0)
    
    def estimate_prevalence(
        self, 
        disease: str, 
        zip_code: str
    ) -> Optional[ChronicDiseaseEstimate]:
        """Estimate chronic disease prevalence for a ZIP code"""
        
        if disease not in CHRONIC_DISEASES:
            print(f"Unknown disease: {disease}")
            return None
        
        features = self.get_environmental_features(zip_code)
        if not features:
            print(f"No data for ZIP {zip_code}")
            return None
        
        population = features['population']
        if population <= 0:
            return None
        
        # Calculate risk factors
        risk_factors = self.calculate_risk_factors(features, disease)
        
        # Get baseline and adjust
        baseline = self.get_baseline_prevalence(disease)
        
        # If we have a trained model, use it
        if disease in self.models:
            model = self.models[disease]
            feature_df = pd.DataFrame([features])
            try:
                prevalence = float(model.predict(feature_df)[0])
                confidence = 'High (ML Model)'
            except:
                prevalence = baseline * risk_factors['combined']
                confidence = 'Medium (Risk Adjusted)'
        else:
            # Use risk-adjusted baseline
            prevalence = baseline * risk_factors['combined']
            confidence = 'Medium (Risk Adjusted)'
        
        # Clamp to reasonable range
        prevalence = max(1.0, min(prevalence, baseline * 2.5))
        
        # Calculate cases and costs
        estimated_cases = int(population * prevalence / 100)
        avg_cost = self.AVG_COSTS.get(disease, 10000)
        estimated_annual_cost = estimated_cases * avg_cost
        
        # Determine risk level
        thresholds = self.RISK_THRESHOLDS.get(disease, {'low': 5, 'moderate': 10, 'high': 15})
        if prevalence < thresholds['low']:
            risk_level = 'Low'
        elif prevalence < thresholds['moderate']:
            risk_level = 'Moderate'
        elif prevalence < thresholds['high']:
            risk_level = 'High'
        else:
            risk_level = 'Very High'
        
        disease_info = CHRONIC_DISEASES[disease]
        
        return ChronicDiseaseEstimate(
            disease=disease,
            disease_name=disease_info['name'],
            zip_code=zip_code,
            prevalence_pct=round(prevalence, 2),
            estimated_cases=estimated_cases,
            population=population,
            cost_per_case=disease_info['cost_per_year'],
            estimated_annual_cost=estimated_annual_cost,
            risk_level=risk_level,
            risk_factors=risk_factors,
            confidence=confidence
        )
    
    def estimate_all_diseases(self, zip_code: str) -> List[ChronicDiseaseEstimate]:
        """Estimate all chronic diseases for a ZIP code"""
        estimates = []
        
        for disease in CHRONIC_DISEASES.keys():
            estimate = self.estimate_prevalence(disease, zip_code)
            if estimate:
                estimates.append(estimate)
        
        # Sort by estimated annual cost
        estimates.sort(key=lambda x: x.estimated_annual_cost, reverse=True)
        
        return estimates
    
    def get_insurance_cost_summary(self, zip_code: str) -> Dict:
        """Get comprehensive insurance cost summary for a ZIP"""
        estimates = self.estimate_all_diseases(zip_code)
        
        if not estimates:
            return {'error': 'No data available'}
        
        total_cases = sum(e.estimated_cases for e in estimates)
        total_cost = sum(e.estimated_annual_cost for e in estimates)
        population = estimates[0].population
        
        return {
            'zip_code': zip_code,
            'population': population,
            'total_chronic_disease_cases': total_cases,
            'total_estimated_annual_cost': total_cost,
            'cost_per_capita': round(total_cost / population, 2) if population > 0 else 0,
            'diseases': [
                {
                    'disease': e.disease_name,
                    'prevalence_pct': e.prevalence_pct,
                    'estimated_cases': e.estimated_cases,
                    'annual_cost': e.estimated_annual_cost,
                    'risk_level': e.risk_level
                }
                for e in estimates
            ],
            'risk_factors': estimates[0].risk_factors
        }
    
    def store_estimates(self, zip_code: str, model_version: str = "v1.0") -> Dict:
        """Store chronic disease estimates in database"""
        estimates = self.estimate_all_diseases(zip_code)
        
        if not estimates:
            return {'error': 'No estimates to store'}
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Store individual disease estimates
        for e in estimates:
            cursor.execute('''
                INSERT OR REPLACE INTO chronic_disease_estimates
                (zip_code, disease, disease_name, prevalence_pct, estimated_cases,
                 population, estimated_annual_cost, risk_level,
                 poverty_factor, education_factor, income_factor, air_quality_factor,
                 combined_risk_score, model_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                zip_code,
                e.disease,
                e.disease_name,
                e.prevalence_pct,
                e.estimated_cases,
                int(e.population),
                e.estimated_annual_cost,
                e.risk_level,
                e.risk_factors.get('poverty', 1.0),
                e.risk_factors.get('education', 1.0),
                e.risk_factors.get('income', 1.0),
                e.risk_factors.get('air_quality', 1.0),
                e.risk_factors.get('combined', 1.0),
                model_version
            ))
        
        # Store summary
        total_cases = sum(e.estimated_cases for e in estimates)
        total_cost = sum(e.estimated_annual_cost for e in estimates)
        population = int(estimates[0].population)
        
        highest_cost = max(estimates, key=lambda x: x.estimated_annual_cost)
        highest_prev = max(estimates, key=lambda x: x.prevalence_pct)
        
        cursor.execute('''
            INSERT OR REPLACE INTO chronic_disease_zip_summary
            (zip_code, population, total_chronic_cases, total_annual_cost,
             cost_per_capita, pmpm_cost, diseases_analyzed,
             highest_cost_disease, highest_prevalence_disease,
             combined_risk_score, model_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            zip_code,
            population,
            total_cases,
            total_cost,
            round(total_cost / population, 2) if population > 0 else 0,
            round(total_cost / population / 12, 2) if population > 0 else 0,
            len(estimates),
            highest_cost.disease_name,
            highest_prev.disease_name,
            estimates[0].risk_factors.get('combined', 1.0),
            model_version
        ))
        
        conn.commit()
        conn.close()
        
        print(f"[DB] Stored {len(estimates)} chronic disease estimates for ZIP {zip_code}")
        
        return {
            'diseases_stored': len(estimates),
            'total_cost': total_cost,
            'model_version': model_version
        }


def print_chronic_disease_report(estimates: List[ChronicDiseaseEstimate]):
    """Print formatted chronic disease report"""
    if not estimates:
        print("No estimates available")
        return
    
    print("\n" + "=" * 120)
    print("  CHRONIC DISEASE PREVALENCE & INSURANCE COST ESTIMATES")
    print("=" * 120)
    
    print(f"\nZIP Code: {estimates[0].zip_code}")
    print(f"Population: {estimates[0].population:,}")
    print()
    
    # Summary
    total_cases = sum(e.estimated_cases for e in estimates)
    total_cost = sum(e.estimated_annual_cost for e in estimates)
    
    print(f"{'Disease':<25} {'Prevalence':>12} {'Est. Cases':>12} {'Cost/Case':>18} {'Annual Cost':>18} {'Risk':>12}")
    print("-" * 120)
    
    for e in estimates:
        print(f"{e.disease_name:<25} {e.prevalence_pct:>11.1f}% {e.estimated_cases:>12,} {e.cost_per_case:>18} ${e.estimated_annual_cost:>16,.0f} {e.risk_level:>12}")
    
    print("-" * 120)
    print(f"{'TOTAL':<25} {'':<12} {total_cases:>12,} {'':<18} ${total_cost:>16,.0f}")
    print("-" * 120)
    
    # Cost per capita
    population = estimates[0].population
    print(f"\nCost Per Capita: ${total_cost/population:,.2f}/year")
    print(f"Cost Per Member Per Month (PMPM): ${total_cost/population/12:,.2f}")
    
    # Risk factors
    print("\n" + "=" * 80)
    print("  RISK FACTOR ANALYSIS")
    print("=" * 80)
    factors = estimates[0].risk_factors
    print(f"\n  Poverty Impact:      {factors['poverty']:.2f}x  {'⚠️ Elevated' if factors['poverty'] > 1.1 else '✓ Normal'}")
    print(f"  Education Impact:    {factors['education']:.2f}x  {'⚠️ Elevated' if factors['education'] > 1.1 else '✓ Normal'}")
    print(f"  Income Impact:       {factors['income']:.2f}x  {'⚠️ Elevated' if factors['income'] > 1.1 else '✓ Normal'}")
    print(f"  Air Quality Impact:  {factors['air_quality']:.2f}x  {'⚠️ Elevated' if factors['air_quality'] > 1.1 else '✓ Normal'}")
    print(f"  Water Quality Impact:{factors['water_quality']:.2f}x  {'⚠️ Elevated' if factors['water_quality'] > 1.1 else '✓ Normal'}")
    print(f"  Housing Impact:      {factors['housing']:.2f}x  {'⚠️ Elevated' if factors['housing'] > 1.1 else '✓ Normal'}")
    print(f"\n  Combined Risk Score: {factors['combined']:.2f}x")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Chronic Disease Risk Prediction')
    parser.add_argument('zip_code', help='ZIP code to analyze')
    parser.add_argument('--disease', help='Specific disease to analyze')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    parser.add_argument('--store', action='store_true', help='Store estimates in database')
    parser.add_argument('--model-version', default='v1.0', help='Model version tag')
    
    args = parser.parse_args()
    
    service = ChronicDiseaseService()
    
    if args.store:
        # Store estimates in database
        print(f"\n{'=' * 80}")
        print(f"  STORING CHRONIC DISEASE ESTIMATES")
        print(f"{'=' * 80}")
        result = service.store_estimates(args.zip_code, args.model_version)
        estimates = service.estimate_all_diseases(args.zip_code)
        print_chronic_disease_report(estimates)
        print(f"\n✅ Stored {result['diseases_stored']} disease estimates to database")
    elif args.disease:
        estimate = service.estimate_prevalence(args.disease, args.zip_code)
        if estimate:
            print_chronic_disease_report([estimate])
    elif args.json:
        summary = service.get_insurance_cost_summary(args.zip_code)
        print(json.dumps(summary, indent=2))
    else:
        estimates = service.estimate_all_diseases(args.zip_code)
        print_chronic_disease_report(estimates)


if __name__ == '__main__':
    main()
