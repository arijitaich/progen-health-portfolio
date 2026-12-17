"""
Population-Adjusted Disease Estimates Service

Combines trained ML models with census population data to generate:
- Incidence rates per 100,000 population
- Population-weighted predictions
- Comparative estimates across ZIP codes
- Risk stratification based on demographics
"""

import sqlite3
import os
import sys
import json
import joblib
import pandas as pd
import numpy as np
from datetime import datetime
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from pathlib import Path

# Database path
DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'insurer-platform', 'progen_adherence.db'
)

MODELS_DIR = Path(__file__).parent / 'trained_models'


@dataclass
class DiseaseEstimate:
    """Population-adjusted disease estimate"""
    disease: str
    zip_code: str
    year: int
    month: int
    predicted_cases: float
    population: int
    incidence_rate_per_100k: float
    risk_level: str  # Low, Moderate, High, Very High
    confidence_interval: Tuple[float, float]
    demographic_factors: Dict[str, float]


class PopulationEstimatesService:
    """Generate population-adjusted disease predictions"""
    
    # CDC thresholds for incidence rates (per 100,000) - general guidelines
    RISK_THRESHOLDS = {
        'Influenza (ILI)': {'low': 50, 'moderate': 100, 'high': 200},
        'HIV': {'low': 5, 'moderate': 15, 'high': 30},
        'Malaria': {'low': 1, 'moderate': 5, 'high': 10},
        'Gonorrhea': {'low': 100, 'moderate': 200, 'high': 400},
        'Pertussis': {'low': 5, 'moderate': 15, 'high': 30},
        'Mumps': {'low': 1, 'moderate': 5, 'high': 10},
        'Measles': {'low': 0.5, 'moderate': 2, 'high': 5},
        'Lyme disease': {'low': 10, 'moderate': 50, 'high': 100},
        'Acute type A viral hepatitis': {'low': 1, 'moderate': 3, 'high': 10},
        'Legionella infection': {'low': 1, 'moderate': 3, 'high': 5},
        'AIDS': {'low': 5, 'moderate': 15, 'high': 30},
        'COVID-19': {'low': 100, 'moderate': 500, 'high': 1000},
        'default': {'low': 10, 'moderate': 50, 'high': 100}
    }
    
    def __init__(self, db_path: str = DB_PATH, zip_code: str = None):
        self.db_path = db_path
        self.zip_code = zip_code
        self.models = {}
        self.feature_columns = {}
        if zip_code:
            self._load_trained_models(zip_code)
    
    def _load_trained_models(self, zip_code: str):
        """Load all trained disease-specific models for a ZIP code"""
        if not MODELS_DIR.exists():
            print(f"[PopEstimates] Models directory not found: {MODELS_DIR}")
            return
        
        # Models are saved as {zip}_{disease}.pkl
        for model_file in MODELS_DIR.glob(f'{zip_code}_*.pkl'):
            # Extract disease name from filename
            filename = model_file.stem
            disease_name = filename.replace(f'{zip_code}_', '').replace('_', ' ')
            # Handle special cases like (ILI)
            disease_name = disease_name.replace('(', '(').replace(')', ')')
            
            try:
                model_data = joblib.load(model_file)
                self.models[disease_name] = model_data['model']
                self.feature_columns[disease_name] = model_data.get('features', [])
                print(f"[PopEstimates] Loaded model: {disease_name}")
            except Exception as e:
                print(f"[PopEstimates] Error loading {disease_name}: {e}")
        
        print(f"[PopEstimates] Loaded {len(self.models)} disease models for ZIP {zip_code}")
    
    def get_census_data(self, zip_code: str) -> Optional[Dict]:
        """Get census/demographic data for a ZIP code"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                zip_code,
                total_population,
                median_household_income,
                poverty_rate_pct,
                pct_bachelors_or_higher,
                pct_rent_burdened_renters,
                pct_owner_occupied,
                white_alone_count,
                black_alone_count,
                hispanic_latino_origin_count
            FROM census_acs_data
            WHERE zip_code = ?
        ''', (zip_code,))
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return {
            'zip_code': row[0],
            'total_population': row[1] or 0,
            'median_household_income': row[2] or 0,
            'poverty_rate_pct': row[3] or 0,
            'pct_bachelors_or_higher': row[4] or 0,
            'pct_rent_burdened_renters': row[5] or 0,
            'pct_owner_occupied': row[6] or 0,
            'white_alone_count': row[7] or 0,
            'black_alone_count': row[8] or 0,
            'hispanic_latino_origin_count': row[9] or 0
        }
    
    def get_environmental_data(self, zip_code: str, year: int, month: int) -> Dict:
        """Get environmental factors for prediction"""
        conn = sqlite3.connect(self.db_path)
        
        # Climate data
        climate_query = '''
            SELECT temperature_avg, precipitation, heating_degree_days, cooling_degree_days
            FROM climate_monthly_zip
            WHERE zip_code = ? AND year = ? AND month = ?
        '''
        climate_df = pd.read_sql_query(climate_query, conn, params=[zip_code, year, month])
        
        # Air quality data
        air_query = '''
            SELECT avg_aqi, pm25_avg, ozone_avg, no2_avg, days_unhealthy, days_very_unhealthy
            FROM air_quality_monthly
            WHERE zip_code = ? AND year = ? AND month = ?
        '''
        air_df = pd.read_sql_query(air_query, conn, params=[zip_code, year, month])
        
        conn.close()
        
        result = {}
        if len(climate_df) > 0:
            result.update(climate_df.iloc[0].to_dict())
        if len(air_df) > 0:
            result.update(air_df.iloc[0].to_dict())
        
        return result
    
    def calculate_incidence_rate(self, cases: float, population: int) -> float:
        """Calculate incidence rate per 100,000 population"""
        if population <= 0:
            return 0.0
        return (cases / population) * 100000
    
    def get_risk_level(self, disease: str, incidence_rate: float) -> str:
        """Determine risk level based on incidence rate"""
        thresholds = self.RISK_THRESHOLDS.get(disease, self.RISK_THRESHOLDS['default'])
        
        if incidence_rate < thresholds['low']:
            return 'Low'
        elif incidence_rate < thresholds['moderate']:
            return 'Moderate'
        elif incidence_rate < thresholds['high']:
            return 'High'
        else:
            return 'Very High'
    
    def calculate_demographic_risk_factors(self, census_data: Dict) -> Dict[str, float]:
        """Calculate demographic risk factors that affect disease spread"""
        factors = {}
        
        population = census_data.get('total_population', 1)
        
        # Poverty factor (higher poverty = higher disease risk)
        poverty_rate = census_data.get('poverty_rate_pct', 0)
        factors['poverty_risk_multiplier'] = 1.0 + (poverty_rate / 100) * 0.5
        
        # Education factor (lower education = higher risk for some diseases)
        education_rate = census_data.get('pct_bachelors_or_higher', 0)
        factors['education_protection'] = 1.0 - (education_rate / 100) * 0.2
        
        # Housing density factor (renters often in denser housing)
        renter_rate = 100 - census_data.get('pct_owner_occupied', 50)
        factors['density_risk_multiplier'] = 1.0 + (renter_rate / 100) * 0.3
        
        # Income factor (lower income = reduced healthcare access)
        income = census_data.get('median_household_income', 50000)
        income_factor = max(0.5, min(1.5, 75000 / max(income, 1)))
        factors['income_risk_multiplier'] = income_factor
        
        # Combined demographic risk score
        factors['combined_risk_score'] = (
            factors['poverty_risk_multiplier'] * 
            factors['education_protection'] * 
            factors['density_risk_multiplier'] * 
            factors['income_risk_multiplier']
        )
        
        return factors
    
    def generate_estimate(
        self, 
        disease: str, 
        zip_code: str, 
        year: int, 
        month: int,
        use_demographic_adjustment: bool = True
    ) -> Optional[DiseaseEstimate]:
        """Generate a population-adjusted disease estimate"""
        
        # Get census data
        census_data = self.get_census_data(zip_code)
        if not census_data:
            print(f"[PopEstimates] No census data for ZIP {zip_code}")
            return None
        
        population = census_data['total_population']
        if population <= 0:
            print(f"[PopEstimates] Invalid population for ZIP {zip_code}")
            return None
        
        # Check if we have a model for this disease
        if disease not in self.models:
            print(f"[PopEstimates] No trained model for {disease}")
            return None
        
        # Get environmental data
        env_data = self.get_environmental_data(zip_code, year, month)
        
        # Prepare features for prediction
        features = {
            'year': year,
            'month': month,
            'month_sin': np.sin(2 * np.pi * month / 12),
            'month_cos': np.cos(2 * np.pi * month / 12),
            'quarter': (month - 1) // 3 + 1,
            **env_data,
            'total_population': population,
            'median_household_income': census_data.get('median_household_income', 0),
            'poverty_rate_pct': census_data.get('poverty_rate_pct', 0),
            'pct_bachelors_or_higher': census_data.get('pct_bachelors_or_higher', 0),
            'pct_rent_burdened_renters': census_data.get('pct_rent_burdened_renters', 0),
            'pct_owner_occupied': census_data.get('pct_owner_occupied', 0),
        }
        
        # Create feature dataframe
        feature_df = pd.DataFrame([features])
        
        # Get expected features for this model
        expected_features = self.feature_columns.get(disease, [])
        
        # Align columns
        for col in expected_features:
            if col not in feature_df.columns:
                feature_df[col] = 0
        
        # Select only the expected features in order
        if expected_features:
            feature_df = feature_df.reindex(columns=expected_features, fill_value=0)
        
        # Make prediction
        try:
            model = self.models[disease]
            predicted_cases = float(model.predict(feature_df)[0])
            predicted_cases = max(0, predicted_cases)  # No negative cases
        except Exception as e:
            print(f"[PopEstimates] Prediction error for {disease}: {e}")
            return None
        
        # Calculate demographic risk factors
        demographic_factors = self.calculate_demographic_risk_factors(census_data)
        
        # Apply demographic adjustment if requested
        if use_demographic_adjustment:
            adjusted_cases = predicted_cases * demographic_factors['combined_risk_score']
        else:
            adjusted_cases = predicted_cases
        
        # Calculate incidence rate
        incidence_rate = self.calculate_incidence_rate(adjusted_cases, population)
        
        # Determine risk level
        risk_level = self.get_risk_level(disease, incidence_rate)
        
        # Calculate confidence interval (simple +/- 25% for now)
        ci_lower = max(0, incidence_rate * 0.75)
        ci_upper = incidence_rate * 1.25
        
        return DiseaseEstimate(
            disease=disease,
            zip_code=zip_code,
            year=year,
            month=month,
            predicted_cases=round(adjusted_cases, 1),
            population=population,
            incidence_rate_per_100k=round(incidence_rate, 2),
            risk_level=risk_level,
            confidence_interval=(round(ci_lower, 2), round(ci_upper, 2)),
            demographic_factors=demographic_factors
        )
    
    def generate_all_estimates(
        self, 
        zip_code: str, 
        year: int, 
        month: int
    ) -> List[DiseaseEstimate]:
        """Generate estimates for all trained diseases"""
        estimates = []
        
        for disease in self.models.keys():
            estimate = self.generate_estimate(disease, zip_code, year, month)
            if estimate:
                estimates.append(estimate)
        
        # Sort by incidence rate (highest risk first)
        estimates.sort(key=lambda x: x.incidence_rate_per_100k, reverse=True)
        
        return estimates
    
    def compare_zip_codes(
        self, 
        zip_codes: List[str], 
        disease: str, 
        year: int, 
        month: int
    ) -> pd.DataFrame:
        """Compare disease estimates across multiple ZIP codes"""
        results = []
        
        for zip_code in zip_codes:
            estimate = self.generate_estimate(disease, zip_code, year, month)
            if estimate:
                results.append({
                    'zip_code': zip_code,
                    'population': estimate.population,
                    'predicted_cases': estimate.predicted_cases,
                    'incidence_rate': estimate.incidence_rate_per_100k,
                    'risk_level': estimate.risk_level,
                    'ci_lower': estimate.confidence_interval[0],
                    'ci_upper': estimate.confidence_interval[1],
                    'demographic_risk': estimate.demographic_factors['combined_risk_score']
                })
        
        return pd.DataFrame(results)
    
    def get_risk_summary(self, zip_code: str, year: int, month: int) -> Dict:
        """Get a comprehensive risk summary for a ZIP code"""
        estimates = self.generate_all_estimates(zip_code, year, month)
        
        if not estimates:
            return {'error': 'No estimates available'}
        
        census_data = self.get_census_data(zip_code)
        
        # Count by risk level
        risk_counts = {'Low': 0, 'Moderate': 0, 'High': 0, 'Very High': 0}
        for est in estimates:
            risk_counts[est.risk_level] += 1
        
        # Top risks
        top_risks = estimates[:5]  # Already sorted by incidence rate
        
        return {
            'zip_code': zip_code,
            'population': census_data['total_population'] if census_data else 0,
            'period': f"{year}-{month:02d}",
            'total_diseases_analyzed': len(estimates),
            'risk_distribution': risk_counts,
            'top_risks': [
                {
                    'disease': e.disease,
                    'incidence_rate': e.incidence_rate_per_100k,
                    'predicted_cases': e.predicted_cases,
                    'risk_level': e.risk_level
                }
                for e in top_risks
            ],
            'demographic_factors': estimates[0].demographic_factors if estimates else {}
        }
    
    def generate_annual_estimates(
        self, 
        zip_code: str, 
        year: int
    ) -> Dict[str, Dict]:
        """Generate annual disease estimates by summing all 12 months"""
        annual_totals = {}
        monthly_breakdown = {}
        
        census_data = self.get_census_data(zip_code)
        population = census_data['total_population'] if census_data else 0
        
        # Generate estimates for each month
        for month in range(1, 13):
            for disease in self.models.keys():
                estimate = self.generate_estimate(disease, zip_code, year, month)
                if estimate:
                    if disease not in annual_totals:
                        annual_totals[disease] = {
                            'total_cases': 0,
                            'monthly_cases': [],
                            'demographic_factors': estimate.demographic_factors
                        }
                    annual_totals[disease]['total_cases'] += estimate.predicted_cases
                    annual_totals[disease]['monthly_cases'].append(estimate.predicted_cases)
        
        # Calculate annual incidence rates
        results = []
        for disease, data in annual_totals.items():
            annual_cases = data['total_cases']
            annual_rate = self.calculate_incidence_rate(annual_cases, population)
            
            # Get annual risk level (rates are now annual)
            annual_risk = self.get_risk_level(disease, annual_rate)
            
            results.append({
                'disease': disease,
                'annual_cases': round(annual_cases, 1),
                'annual_rate_per_100k': round(annual_rate, 2),
                'risk_level': annual_risk,
                'monthly_breakdown': [round(c, 1) for c in data['monthly_cases']],
                'peak_month': data['monthly_cases'].index(max(data['monthly_cases'])) + 1,
                'low_month': data['monthly_cases'].index(min(data['monthly_cases'])) + 1,
                'peak_cases': max(data['monthly_cases']),
                'low_cases': min(data['monthly_cases']),
                'demographic_factors': data['demographic_factors']
            })
        
        # Sort by annual rate
        results.sort(key=lambda x: x['annual_rate_per_100k'], reverse=True)
        
        return {
            'zip_code': zip_code,
            'year': year,
            'population': population,
            'diseases': results
        }
    
    # =========== DATABASE STORAGE METHODS ===========
    
    def store_prediction(self, estimate: DiseaseEstimate, model_version: str = "v1.0"):
        """Store a single prediction in the database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO disease_predictions 
            (zip_code, disease, year, month, predicted_cases, population,
             incidence_rate_per_100k, risk_level, ci_lower, ci_upper,
             demographic_risk_score, model_version, prediction_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            estimate.zip_code,
            estimate.disease,
            estimate.year,
            estimate.month,
            estimate.predicted_cases,
            estimate.population,
            estimate.incidence_rate_per_100k,
            estimate.risk_level,
            estimate.confidence_interval[0],
            estimate.confidence_interval[1],
            estimate.demographic_factors.get('combined_risk_score', 1.0),
            model_version,
            datetime.now().isoformat()
        ))
        
        conn.commit()
        conn.close()
    
    def store_monthly_predictions(
        self, 
        zip_code: str, 
        year: int, 
        model_version: str = "v1.0"
    ) -> int:
        """Generate and store predictions for all diseases for all 12 months"""
        stored_count = 0
        
        for month in range(1, 13):
            for disease in self.models.keys():
                estimate = self.generate_estimate(disease, zip_code, year, month)
                if estimate:
                    self.store_prediction(estimate, model_version)
                    stored_count += 1
        
        print(f"[DB] Stored {stored_count} monthly predictions for ZIP {zip_code}, {year}")
        return stored_count
    
    def store_annual_predictions(
        self, 
        zip_code: str, 
        year: int, 
        model_version: str = "v1.0"
    ) -> int:
        """Generate and store annual summary predictions"""
        annual_data = self.generate_annual_estimates(zip_code, year)
        
        if not annual_data or 'diseases' not in annual_data:
            return 0
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        stored_count = 0
        for d in annual_data['diseases']:
            cursor.execute('''
                INSERT OR REPLACE INTO disease_predictions_annual
                (zip_code, disease, year, annual_cases, annual_rate_per_100k,
                 population, risk_level, peak_month, peak_cases, low_month, low_cases,
                 model_version, prediction_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                zip_code,
                d['disease'],
                year,
                d['annual_cases'],
                d['annual_rate_per_100k'],
                annual_data['population'],
                d['risk_level'],
                d['peak_month'],
                d['peak_cases'],
                d['low_month'],
                d['low_cases'],
                model_version,
                datetime.now().isoformat()
            ))
            stored_count += 1
        
        conn.commit()
        conn.close()
        
        print(f"[DB] Stored {stored_count} annual predictions for ZIP {zip_code}, {year}")
        return stored_count
    
    def store_zip_forecast_summary(
        self, 
        zip_code: str, 
        year: int, 
        model_version: str = "v1.0"
    ):
        """Store ZIP-level forecast summary"""
        annual_data = self.generate_annual_estimates(zip_code, year)
        
        if not annual_data or 'diseases' not in annual_data:
            return
        
        # Calculate totals
        total_cases = sum(d['annual_cases'] for d in annual_data['diseases'])
        population = annual_data['population']
        total_rate = (total_cases / population * 100000) if population > 0 else 0
        
        # Get monthly totals to find peak/low months
        monthly_totals = [0] * 12
        for d in annual_data['diseases']:
            for i, cases in enumerate(d['monthly_breakdown']):
                monthly_totals[i] += cases
        
        highest_month = monthly_totals.index(max(monthly_totals)) + 1
        lowest_month = monthly_totals.index(min(monthly_totals)) + 1
        
        # Get demographic factors from first disease
        demo_factors = annual_data['diseases'][0]['demographic_factors'] if annual_data['diseases'] else {}
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO zip_forecast_summary
            (zip_code, year, population, total_predicted_cases, total_rate_per_100k,
             diseases_tracked, highest_risk_month, highest_risk_cases,
             lowest_risk_month, lowest_risk_cases,
             poverty_risk_multiplier, education_protection, density_risk_multiplier,
             income_risk_multiplier, combined_risk_score,
             model_version, prediction_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            zip_code,
            year,
            population,
            round(total_cases, 1),
            round(total_rate, 2),
            len(annual_data['diseases']),
            highest_month,
            round(max(monthly_totals), 1),
            lowest_month,
            round(min(monthly_totals), 1),
            demo_factors.get('poverty_risk_multiplier', 1.0),
            demo_factors.get('education_protection', 1.0),
            demo_factors.get('density_risk_multiplier', 1.0),
            demo_factors.get('income_risk_multiplier', 1.0),
            demo_factors.get('combined_risk_score', 1.0),
            model_version,
            datetime.now().isoformat()
        ))
        
        conn.commit()
        conn.close()
        
        print(f"[DB] Stored forecast summary for ZIP {zip_code}, {year}")
    
    def store_all_predictions(
        self, 
        zip_code: str, 
        year: int, 
        model_version: str = "v1.0"
    ) -> Dict:
        """Store all predictions: monthly, annual, and summary"""
        monthly_count = self.store_monthly_predictions(zip_code, year, model_version)
        annual_count = self.store_annual_predictions(zip_code, year, model_version)
        self.store_zip_forecast_summary(zip_code, year, model_version)
        
        return {
            'monthly_predictions': monthly_count,
            'annual_predictions': annual_count,
            'summary_stored': True
        }
    
    def get_stored_predictions(
        self, 
        zip_code: str, 
        year: int = None, 
        month: int = None,
        disease: str = None
    ) -> pd.DataFrame:
        """Retrieve stored predictions from database"""
        conn = sqlite3.connect(self.db_path)
        
        query = "SELECT * FROM disease_predictions WHERE zip_code = ?"
        params = [zip_code]
        
        if year:
            query += " AND year = ?"
            params.append(year)
        if month:
            query += " AND month = ?"
            params.append(month)
        if disease:
            query += " AND disease = ?"
            params.append(disease)
        
        query += " ORDER BY year, month, disease"
        
        df = pd.read_sql_query(query, conn, params=params)
        conn.close()
        return df
    
    def get_stored_annual_predictions(
        self, 
        zip_code: str, 
        year: int = None
    ) -> pd.DataFrame:
        """Retrieve stored annual predictions from database"""
        conn = sqlite3.connect(self.db_path)
        
        query = "SELECT * FROM disease_predictions_annual WHERE zip_code = ?"
        params = [zip_code]
        
        if year:
            query += " AND year = ?"
            params.append(year)
        
        query += " ORDER BY annual_rate_per_100k DESC"
        
        df = pd.read_sql_query(query, conn, params=params)
        conn.close()
        return df


def print_estimates_table(estimates: List[DiseaseEstimate], period_type: str = "monthly"):
    """Pretty print estimates table"""
    print("\n" + "=" * 100)
    print(f"  POPULATION-ADJUSTED DISEASE ESTIMATES ({period_type.upper()})")
    print("=" * 100)
    
    if not estimates:
        print("No estimates available")
        return
    
    # Header
    print(f"\nZIP Code: {estimates[0].zip_code}")
    print(f"Population: {estimates[0].population:,}")
    print(f"Period: {estimates[0].year}-{estimates[0].month:02d}")
    print()
    
    print(f"{'Disease':<35} {'Cases':>10} {'Rate/100K':>12} {'Risk Level':>12} {'95% CI':>20}")
    print("-" * 100)
    
    for est in estimates:
        ci_str = f"({est.confidence_interval[0]:.1f} - {est.confidence_interval[1]:.1f})"
        print(f"{est.disease:<35} {est.predicted_cases:>10.1f} {est.incidence_rate_per_100k:>12.2f} {est.risk_level:>12} {ci_str:>20}")
    
    print("-" * 100)
    
    # Demographic factors
    print("\nDemographic Risk Factors:")
    factors = estimates[0].demographic_factors
    print(f"  Poverty Risk Multiplier:    {factors['poverty_risk_multiplier']:.3f}")
    print(f"  Education Protection:       {factors['education_protection']:.3f}")
    print(f"  Density Risk Multiplier:    {factors['density_risk_multiplier']:.3f}")
    print(f"  Income Risk Multiplier:     {factors['income_risk_multiplier']:.3f}")
    print(f"  Combined Risk Score:        {factors['combined_risk_score']:.3f}")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Generate population-adjusted disease estimates')
    parser.add_argument('zip_code', help='ZIP code to analyze')
    parser.add_argument('--year', type=int, default=datetime.now().year, help='Year for prediction')
    parser.add_argument('--month', type=int, default=datetime.now().month, help='Month for prediction')
    parser.add_argument('--disease', help='Specific disease to analyze')
    parser.add_argument('--compare', nargs='+', help='Compare multiple ZIP codes')
    parser.add_argument('--summary', action='store_true', help='Show risk summary')
    parser.add_argument('--annual', action='store_true', help='Show annual estimates (all 12 months)')
    parser.add_argument('--store', action='store_true', help='Store predictions in database')
    parser.add_argument('--model-version', default='v1.0', help='Model version tag for stored predictions')
    
    args = parser.parse_args()
    
    # Initialize service with the target ZIP code to load its models
    service = PopulationEstimatesService(zip_code=args.zip_code)
    
    if args.store:
        # Store all predictions in database
        print(f"\n{'=' * 80}")
        print(f"  STORING PREDICTIONS TO DATABASE")
        print(f"{'=' * 80}")
        print(f"\nZIP Code: {args.zip_code}")
        print(f"Year: {args.year}")
        print(f"Model Version: {args.model_version}")
        print()
        
        result = service.store_all_predictions(args.zip_code, args.year, args.model_version)
        
        print(f"\n{'=' * 80}")
        print(f"  STORAGE COMPLETE")
        print(f"{'=' * 80}")
        print(f"  Monthly predictions stored: {result['monthly_predictions']}")
        print(f"  Annual predictions stored:  {result['annual_predictions']}")
        print(f"  Summary stored:             {result['summary_stored']}")
        print()
        
        # Show what was stored
        print("\nStored Annual Predictions:")
        df = service.get_stored_annual_predictions(args.zip_code, args.year)
        if len(df) > 0:
            print(df[['disease', 'annual_cases', 'annual_rate_per_100k', 'risk_level', 'peak_month']].to_string(index=False))
    
    elif args.annual:
        # Show annual estimates
        annual_data = service.generate_annual_estimates(args.zip_code, args.year)
        print_annual_estimates(annual_data)
    
    elif args.summary:
        # Show comprehensive risk summary
        summary = service.get_risk_summary(args.zip_code, args.year, args.month)
        print("\n" + "=" * 80)
        print("  COMPREHENSIVE RISK SUMMARY")
        print("=" * 80)
        print(json.dumps(summary, indent=2))
    
    elif args.compare:
        # Compare ZIP codes
        zip_codes = [args.zip_code] + args.compare
        disease = args.disease or 'Influenza (ILI)'
        
        print(f"\n{'=' * 80}")
        print(f"  COMPARING {disease} ACROSS ZIP CODES")
        print(f"{'=' * 80}")
        
        df = service.compare_zip_codes(zip_codes, disease, args.year, args.month)
        print(df.to_string(index=False))
    
    elif args.disease:
        # Single disease estimate
        estimate = service.generate_estimate(args.disease, args.zip_code, args.year, args.month)
        if estimate:
            print_estimates_table([estimate])
        else:
            print(f"Could not generate estimate for {args.disease}")
    
    else:
        # All diseases for this ZIP
        estimates = service.generate_all_estimates(args.zip_code, args.year, args.month)
        print_estimates_table(estimates)


def print_annual_estimates(annual_data: Dict):
    """Pretty print annual estimates with monthly breakdown"""
    print("\n" + "=" * 120)
    print(f"  ANNUAL DISEASE ESTIMATES - {annual_data['year']}")
    print("=" * 120)
    
    print(f"\nZIP Code: {annual_data['zip_code']}")
    print(f"Population: {annual_data['population']:,}")
    print(f"Year: {annual_data['year']}")
    print()
    
    # Header
    print(f"{'Disease':<35} {'Annual Cases':>12} {'Rate/100K/yr':>14} {'Risk':>10} {'Peak Month':>12}")
    print("-" * 120)
    
    month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    for d in annual_data['diseases']:
        peak = month_names[d['peak_month'] - 1]
        print(f"{d['disease']:<35} {d['annual_cases']:>12.1f} {d['annual_rate_per_100k']:>14.2f} {d['risk_level']:>10} {peak:>12}")
    
    print("-" * 120)
    
    # Monthly breakdown for top diseases
    print("\n" + "=" * 120)
    print("  MONTHLY BREAKDOWN (Top 5 Diseases)")
    print("=" * 120)
    print()
    
    header = f"{'Disease':<30}" + "".join([f"{m:>8}" for m in month_names]) + f"{'TOTAL':>10}"
    print(header)
    print("-" * 120)
    
    for d in annual_data['diseases'][:5]:
        row = f"{d['disease'][:29]:<30}"
        for cases in d['monthly_breakdown']:
            row += f"{cases:>8.1f}"
        row += f"{d['annual_cases']:>10.1f}"
        print(row)
    
    print("-" * 120)
    
    # Demographic factors
    if annual_data['diseases']:
        factors = annual_data['diseases'][0]['demographic_factors']
        print("\nDemographic Risk Factors:")
        print(f"  Poverty Risk Multiplier:    {factors['poverty_risk_multiplier']:.3f}")
        print(f"  Education Protection:       {factors['education_protection']:.3f}")
        print(f"  Density Risk Multiplier:    {factors['density_risk_multiplier']:.3f}")
        print(f"  Income Risk Multiplier:     {factors['income_risk_multiplier']:.3f}")
        print(f"  Combined Risk Score:        {factors['combined_risk_score']:.3f}")


if __name__ == '__main__':
    main()
