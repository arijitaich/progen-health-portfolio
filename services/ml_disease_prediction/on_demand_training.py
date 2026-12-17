"""
On-Demand Disease Prediction Training Service

This service allows users to:
1. Fetch outbreak data for a specific ZIP code using Gemini Web Search
2. Store the data in the database
3. Train disease-specific ML models for that ZIP
4. Generate predictions for upcoming months

This is a premium feature where insurers can train models for their specific
member ZIP codes rather than requiring a pre-trained nationwide model.
"""

import asyncio
import sqlite3
import os
import sys
import json
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass

# Add parent paths for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# ML imports
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score

try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False

try:
    import lightgbm as lgb
    HAS_LIGHTGBM = True
except ImportError:
    HAS_LIGHTGBM = False

# Database path
DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'insurer-platform',
    'progen_adherence.db'
)

# Models directory
MODELS_DIR = os.path.join(os.path.dirname(__file__), 'trained_models')
os.makedirs(MODELS_DIR, exist_ok=True)


@dataclass
class TrainingResult:
    """Result of a model training operation"""
    zip_code: str
    disease: str
    model_type: str
    samples_used: int
    rmse: float
    r2_score: float
    model_path: str
    trained_at: str
    features_used: List[str]


class OnDemandTrainingService:
    """
    On-demand training service for disease prediction.
    
    Workflow:
    1. User provides a ZIP code
    2. Service fetches 20 years of outbreak data via Gemini
    3. Data is stored in the database
    4. ML models are trained for each disease with sufficient data
    5. Models are saved and ready for predictions
    """
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self.conn = None
        
    def _get_connection(self):
        """Get database connection"""
        if self.conn is None:
            self.conn = sqlite3.connect(self.db_path)
        return self.conn
    
    def _close_connection(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()
            self.conn = None
    
    async def fetch_and_store_outbreak_data(self, zip_code: str, years: int = 20) -> Dict:
        """
        Fetch outbreak data for a ZIP code and store in database.
        
        Args:
            zip_code: ZIP code to fetch data for
            years: Number of years of historical data (default 20)
            
        Returns:
            Dictionary with fetch results and statistics
        """
        # Import outbreak service
        from outbreak_data_service.outbreak_service import OutbreakDataService
        
        print("=" * 70)
        print(f"  FETCHING OUTBREAK DATA FOR ZIP {zip_code}")
        print("=" * 70)
        
        results = {
            'zip_code': zip_code,
            'status': 'pending',
            'records_fetched': 0,
            'diseases_found': [],
            'year_range': None,
            'sources': {},
            'errors': []
        }
        
        try:
            async with OutbreakDataService() as service:
                # Fetch comprehensive outbreak history
                data = await service.get_outbreak_history(
                    zip_code=zip_code,
                    years=years,
                    include_realtime=True
                )
                
                if 'error' in data:
                    results['status'] = 'error'
                    results['errors'].append(data['error'])
                    return results
                
                # Store in database
                records = data.get('records', [])
                monthly_data = data.get('monthly_outbreak_data', {})
                
                results['records_fetched'] = len(records)
                results['year_range'] = (
                    datetime.now().year - years,
                    datetime.now().year
                )
                results['sources'] = data.get('sources', {})
                
                # Store monthly data
                stored_count = self._store_outbreak_records(
                    zip_code=zip_code,
                    monthly_data=monthly_data,
                    county=data.get('county', ''),
                    state=data.get('state', '')
                )
                
                results['records_stored'] = stored_count
                
                # Get unique diseases
                conn = self._get_connection()
                cursor = conn.execute('''
                    SELECT DISTINCT disease FROM outbreak_monthly_data
                    WHERE zip_code = ?
                ''', (zip_code,))
                results['diseases_found'] = [row[0] for row in cursor.fetchall()]
                
                results['status'] = 'success'
                
                print(f"\n✓ Stored {stored_count} records for {len(results['diseases_found'])} diseases")
                
        except Exception as e:
            results['status'] = 'error'
            results['errors'].append(str(e))
            import traceback
            traceback.print_exc()
        
        return results
    
    def _store_outbreak_records(self, zip_code: str, monthly_data: Dict, 
                                 county: str, state: str) -> int:
        """Store outbreak records in database"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        stored_count = 0
        
        # Process monthly data - format is {"2005-01": {"total_cases": X, "diseases": {...}}}
        for month_key, month_data in monthly_data.items():
            # Parse year-month key (format: "2005-01")
            try:
                year_str, month_str = month_key.split('-')
                year = int(year_str)
                month = int(month_str)
            except (ValueError, AttributeError):
                continue
            
            # Get diseases dict - handle both formats
            if isinstance(month_data, dict):
                diseases = month_data.get('diseases', {})
                if not diseases and 'total_cases' not in month_data:
                    # Old format: month_data is already the diseases dict
                    diseases = month_data
            else:
                continue
                
            for disease, cases in diseases.items():
                # Handle both formats: cases can be int or dict with 'cases' key
                if isinstance(cases, dict):
                    case_count = cases.get('cases', 0)
                    sources = cases.get('sources', [])
                    source_str = ', '.join(sources) if sources else 'Unknown'
                else:
                    case_count = int(cases) if cases else 0
                    source_str = 'Aggregated'
                
                # Determine confidence based on source
                if 'CDC' in source_str or 'NNDSS' in source_str:
                    confidence = 'high'
                elif 'Gemini' in source_str:
                    confidence = 'medium'
                else:
                    confidence = 'low'
                    
                try:
                    cursor.execute('''
                        INSERT OR REPLACE INTO outbreak_monthly_data
                        (zip_code, year, month, disease, case_count, source, confidence, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ''', (zip_code, year, month, disease, case_count, source_str, confidence))
                    stored_count += 1
                except Exception as e:
                    print(f"Error storing {disease} for {year}-{month}: {e}")
        
        # Update summary table
        cursor.execute('''
            INSERT OR REPLACE INTO outbreak_zip_summary
            (zip_code, county, state, year_range_start, year_range_end, 
             total_records, total_diseases, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, 
                    (SELECT COUNT(DISTINCT disease) FROM outbreak_monthly_data WHERE zip_code = ?),
                    CURRENT_TIMESTAMP)
        ''', (zip_code, county, state, 
              datetime.now().year - 20, datetime.now().year,
              stored_count, zip_code))
        
        conn.commit()
        return stored_count
    
    def get_training_data_for_zip(self, zip_code: str, disease: str = None) -> pd.DataFrame:
        """
        Build training dataset combining outbreak and environmental data.
        
        Args:
            zip_code: ZIP code
            disease: Specific disease (None for all diseases)
            
        Returns:
            DataFrame with features and target
        """
        conn = self._get_connection()
        
        # Build query for outbreak data
        if disease:
            outbreak_query = '''
                SELECT year, month, disease, case_count
                FROM outbreak_monthly_data
                WHERE zip_code = ? AND disease = ?
                ORDER BY year, month
            '''
            outbreak_df = pd.read_sql_query(outbreak_query, conn, params=[zip_code, disease])
        else:
            outbreak_query = '''
                SELECT year, month, disease, case_count
                FROM outbreak_monthly_data
                WHERE zip_code = ?
                ORDER BY year, month, disease
            '''
            outbreak_df = pd.read_sql_query(outbreak_query, conn, params=[zip_code])
        
        if len(outbreak_df) == 0:
            return pd.DataFrame()
        
        # Get climate data
        climate_query = '''
            SELECT year, month, temperature_avg, precipitation,
                   heating_degree_days, cooling_degree_days
            FROM climate_monthly_zip
            WHERE zip_code = ?
        '''
        climate_df = pd.read_sql_query(climate_query, conn, params=[zip_code])
        
        # Get air quality data
        air_query = '''
            SELECT year, month, avg_aqi, pm25_avg, ozone_avg, no2_avg,
                   days_unhealthy, days_very_unhealthy
            FROM air_quality_monthly
            WHERE zip_code = ?
        '''
        air_df = pd.read_sql_query(air_query, conn, params=[zip_code])
        
        # Get census/demographic data (static)
        census_query = '''
            SELECT total_population, median_household_income, poverty_rate_pct,
                   pct_bachelors_or_higher, pct_rent_burdened_renters,
                   pct_owner_occupied
            FROM census_acs_data
            WHERE zip_code = ?
        '''
        census_df = pd.read_sql_query(census_query, conn, params=[zip_code])
        
        # Merge datasets
        merged = outbreak_df.copy()
        
        if len(climate_df) > 0:
            merged = merged.merge(climate_df, on=['year', 'month'], how='left')
        
        if len(air_df) > 0:
            merged = merged.merge(air_df, on=['year', 'month'], how='left')
        
        # Add census data as constant columns
        if len(census_df) > 0:
            for col in census_df.columns:
                merged[col] = census_df.iloc[0][col]
        
        # Add temporal features
        merged['month_sin'] = np.sin(2 * np.pi * merged['month'] / 12)
        merged['month_cos'] = np.cos(2 * np.pi * merged['month'] / 12)
        merged['quarter'] = (merged['month'] - 1) // 3 + 1
        
        # Add lag features (previous month cases)
        if disease:
            merged = merged.sort_values(['year', 'month'])
            merged['cases_lag1'] = merged['case_count'].shift(1)
            merged['cases_lag2'] = merged['case_count'].shift(2)
            merged['cases_lag3'] = merged['case_count'].shift(3)
            merged['cases_rolling_3'] = merged['case_count'].rolling(3).mean()
            merged['cases_rolling_6'] = merged['case_count'].rolling(6).mean()
        
        return merged
    
    def train_disease_model(self, zip_code: str, disease: str,
                            min_samples: int = 24) -> Optional[TrainingResult]:
        """
        Train a prediction model for a specific disease in a specific ZIP.
        
        Args:
            zip_code: ZIP code
            disease: Disease name
            min_samples: Minimum samples required (default 24 = 2 years)
            
        Returns:
            TrainingResult or None if insufficient data
        """
        print(f"\n--- Training model for {disease} in {zip_code} ---")
        
        # Get training data
        df = self.get_training_data_for_zip(zip_code, disease)
        
        if len(df) < min_samples:
            print(f"  ⚠ Insufficient data: {len(df)} samples (need {min_samples})")
            return None
        
        # Remove rows with missing target
        df = df.dropna(subset=['case_count'])
        
        # Define feature columns
        feature_cols = [
            'month_sin', 'month_cos', 'quarter',
            'cases_lag1', 'cases_lag2', 'cases_lag3',
            'cases_rolling_3', 'cases_rolling_6'
        ]
        
        # Add environmental features if available
        env_cols = ['temperature_avg', 'precipitation', 'heating_degree_days', 
                    'cooling_degree_days', 'avg_aqi', 'pm25_avg', 'ozone_avg']
        for col in env_cols:
            if col in df.columns:
                feature_cols.append(col)
        
        # Add demographic features if available
        demo_cols = ['total_population', 'median_household_income', 'poverty_rate_pct']
        for col in demo_cols:
            if col in df.columns:
                feature_cols.append(col)
        
        # Filter to available features and drop NaN rows
        available_features = [c for c in feature_cols if c in df.columns]
        df_clean = df[available_features + ['case_count']].dropna()
        
        if len(df_clean) < min_samples:
            print(f"  ⚠ Insufficient data after cleaning: {len(df_clean)} samples")
            return None
        
        X = df_clean[available_features].values
        y = df_clean['case_count'].values
        
        # Split data (time-based: last 20% for validation)
        split_idx = int(len(X) * 0.8)
        X_train, X_val = X[:split_idx], X[split_idx:]
        y_train, y_val = y[:split_idx], y[split_idx:]
        
        # Scale features
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_val_scaled = scaler.transform(X_val)
        
        # Train model (XGBoost if available, else GradientBoosting)
        if HAS_XGBOOST:
            model = xgb.XGBRegressor(
                n_estimators=200,
                max_depth=6,
                learning_rate=0.1,
                subsample=0.8,
                colsample_bytree=0.8,
                random_state=42,
                verbosity=0
            )
            model_type = 'XGBoost'
        else:
            model = GradientBoostingRegressor(
                n_estimators=200,
                max_depth=6,
                learning_rate=0.1,
                subsample=0.8,
                random_state=42
            )
            model_type = 'GradientBoosting'
        
        model.fit(X_train_scaled, y_train)
        
        # Evaluate
        y_pred = model.predict(X_val_scaled)
        rmse = np.sqrt(mean_squared_error(y_val, y_pred))
        r2 = r2_score(y_val, y_pred)
        
        print(f"  Samples: {len(df_clean)}, Features: {len(available_features)}")
        print(f"  RMSE: {rmse:.2f}, R²: {r2:.4f}")
        
        # Save model
        disease_safe = disease.replace('/', '_').replace(' ', '_').replace(':', '')
        model_filename = f"{zip_code}_{disease_safe}.pkl"
        model_path = os.path.join(MODELS_DIR, model_filename)
        
        model_package = {
            'model': model,
            'scaler': scaler,
            'features': available_features,
            'disease': disease,
            'zip_code': zip_code,
            'trained_at': datetime.now().isoformat(),
            'metrics': {'rmse': rmse, 'r2': r2}
        }
        
        with open(model_path, 'wb') as f:
            pickle.dump(model_package, f)
        
        return TrainingResult(
            zip_code=zip_code,
            disease=disease,
            model_type=model_type,
            samples_used=len(df_clean),
            rmse=rmse,
            r2_score=r2,
            model_path=model_path,
            trained_at=datetime.now().isoformat(),
            features_used=available_features
        )
    
    def train_all_diseases_for_zip(self, zip_code: str, 
                                    min_samples: int = 24) -> List[TrainingResult]:
        """
        Train models for all diseases with sufficient data in a ZIP.
        
        Args:
            zip_code: ZIP code
            min_samples: Minimum samples per disease
            
        Returns:
            List of TrainingResults
        """
        print("=" * 70)
        print(f"  TRAINING ALL DISEASE MODELS FOR ZIP {zip_code}")
        print("=" * 70)
        
        conn = self._get_connection()
        
        # Get all diseases for this ZIP
        cursor = conn.execute('''
            SELECT disease, COUNT(*) as count
            FROM outbreak_monthly_data
            WHERE zip_code = ?
            GROUP BY disease
            ORDER BY count DESC
        ''', (zip_code,))
        
        diseases = cursor.fetchall()
        print(f"\nFound {len(diseases)} diseases in database")
        
        results = []
        successful = 0
        failed = 0
        
        for disease, count in diseases:
            if count < min_samples:
                print(f"\nSkipping {disease}: only {count} samples")
                failed += 1
                continue
            
            result = self.train_disease_model(zip_code, disease, min_samples)
            if result:
                results.append(result)
                successful += 1
            else:
                failed += 1
        
        print("\n" + "=" * 70)
        print(f"  TRAINING COMPLETE")
        print(f"  Successful: {successful}, Failed/Skipped: {failed}")
        print("=" * 70)
        
        return results
    
    def predict(self, zip_code: str, disease: str, 
                target_year: int, target_month: int) -> Optional[Dict]:
        """
        Make a prediction for a specific disease, ZIP, and time.
        
        Returns:
            Dictionary with prediction and confidence
        """
        # Load model
        disease_safe = disease.replace('/', '_').replace(' ', '_').replace(':', '')
        model_filename = f"{zip_code}_{disease_safe}.pkl"
        model_path = os.path.join(MODELS_DIR, model_filename)
        
        if not os.path.exists(model_path):
            return None
        
        with open(model_path, 'rb') as f:
            model_package = pickle.load(f)
        
        model = model_package['model']
        scaler = model_package['scaler']
        features = model_package['features']
        
        # Build feature vector
        conn = self._get_connection()
        
        # Get environmental data for target month
        feature_values = {
            'month_sin': np.sin(2 * np.pi * target_month / 12),
            'month_cos': np.cos(2 * np.pi * target_month / 12),
            'quarter': (target_month - 1) // 3 + 1
        }
        
        # Get lag features (historical cases)
        for lag in [1, 2, 3]:
            lag_year = target_year if target_month > lag else target_year - 1
            lag_month = target_month - lag if target_month > lag else 12 + target_month - lag
            
            cursor = conn.execute('''
                SELECT case_count FROM outbreak_monthly_data
                WHERE zip_code = ? AND disease = ? AND year = ? AND month = ?
            ''', (zip_code, disease, lag_year, lag_month))
            row = cursor.fetchone()
            feature_values[f'cases_lag{lag}'] = row[0] if row else 0
        
        # Calculate rolling averages
        cursor = conn.execute('''
            SELECT AVG(case_count), AVG(case_count)
            FROM (
                SELECT case_count FROM outbreak_monthly_data
                WHERE zip_code = ? AND disease = ?
                ORDER BY year DESC, month DESC
                LIMIT 6
            )
        ''', (zip_code, disease))
        row = cursor.fetchone()
        feature_values['cases_rolling_3'] = row[0] if row and row[0] else 0
        feature_values['cases_rolling_6'] = row[1] if row and row[1] else 0
        
        # Get environmental features
        climate = pd.read_sql_query('''
            SELECT AVG(temperature_avg) as temperature_avg,
                   AVG(precipitation) as precipitation,
                   AVG(heating_degree_days) as heating_degree_days,
                   AVG(cooling_degree_days) as cooling_degree_days
            FROM climate_monthly_zip
            WHERE zip_code = ? AND month = ?
        ''', conn, params=[zip_code, target_month])
        
        if len(climate) > 0:
            for col in climate.columns:
                feature_values[col] = climate.iloc[0][col]
        
        air = pd.read_sql_query('''
            SELECT AVG(avg_aqi) as avg_aqi,
                   AVG(pm25_avg) as pm25_avg,
                   AVG(ozone_avg) as ozone_avg
            FROM air_quality_monthly
            WHERE zip_code = ? AND month = ?
        ''', conn, params=[zip_code, target_month])
        
        if len(air) > 0:
            for col in air.columns:
                feature_values[col] = air.iloc[0][col]
        
        # Build feature vector in correct order
        X = []
        for feat in features:
            X.append(feature_values.get(feat, 0) or 0)
        
        X = np.array([X])
        X_scaled = scaler.transform(X)
        
        # Predict
        prediction = model.predict(X_scaled)[0]
        prediction = max(0, prediction)  # Can't have negative cases
        
        return {
            'zip_code': zip_code,
            'disease': disease,
            'year': target_year,
            'month': target_month,
            'predicted_cases': round(prediction),
            'model_metrics': model_package['metrics'],
            'model_trained_at': model_package['trained_at']
        }
    
    def get_trained_models(self, zip_code: str = None) -> List[Dict]:
        """Get list of all trained models"""
        models = []
        
        for filename in os.listdir(MODELS_DIR):
            if not filename.endswith('.pkl'):
                continue
            
            if zip_code and not filename.startswith(f"{zip_code}_"):
                continue
            
            model_path = os.path.join(MODELS_DIR, filename)
            
            try:
                with open(model_path, 'rb') as f:
                    package = pickle.load(f)
                
                models.append({
                    'zip_code': package['zip_code'],
                    'disease': package['disease'],
                    'trained_at': package['trained_at'],
                    'metrics': package['metrics'],
                    'features': len(package['features'])
                })
            except Exception:
                continue
        
        return models
    
    def close(self):
        """Close resources"""
        self._close_connection()


async def train_for_zip(zip_code: str, years: int = 20, fetch_data: bool = True):
    """
    Complete training workflow for a ZIP code.
    
    Args:
        zip_code: ZIP code to train
        years: Years of historical data
        fetch_data: Whether to fetch new data (False to use existing)
    """
    service = OnDemandTrainingService()
    
    try:
        # Step 1: Fetch outbreak data (if requested)
        if fetch_data:
            print("\n" + "=" * 70)
            print("  STEP 1: FETCHING OUTBREAK DATA")
            print("=" * 70)
            
            fetch_result = await service.fetch_and_store_outbreak_data(zip_code, years)
            
            if fetch_result['status'] != 'success':
                print(f"ERROR: {fetch_result['errors']}")
                return
            
            print(f"\n✓ Fetched {fetch_result['records_fetched']} records")
            print(f"✓ Found {len(fetch_result['diseases_found'])} diseases")
        
        # Step 2: Train models
        print("\n" + "=" * 70)
        print("  STEP 2: TRAINING DISEASE MODELS")
        print("=" * 70)
        
        results = service.train_all_diseases_for_zip(zip_code)
        
        # Step 3: Summary
        print("\n" + "=" * 70)
        print("  TRAINING SUMMARY")
        print("=" * 70)
        
        if results:
            print(f"\n{'Disease':<40} {'Samples':>8} {'RMSE':>10} {'R²':>10}")
            print("-" * 70)
            for r in results:
                print(f"{r.disease:<40} {r.samples_used:>8} {r.rmse:>10.2f} {r.r2_score:>10.4f}")
        
        # Test prediction
        if results:
            print("\n" + "=" * 70)
            print("  SAMPLE PREDICTIONS (Next 3 Months)")
            print("=" * 70)
            
            today = datetime.now()
            for i in range(1, 4):
                future = today + timedelta(days=30 * i)
                print(f"\n{future.strftime('%B %Y')}:")
                
                for r in results[:5]:  # Top 5 diseases
                    pred = service.predict(zip_code, r.disease, future.year, future.month)
                    if pred:
                        print(f"  {r.disease:<35} {pred['predicted_cases']:>6} cases")
        
    finally:
        service.close()


# CLI Entry Point
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='On-Demand Disease Prediction Training')
    parser.add_argument('zip_code', help='ZIP code to train')
    parser.add_argument('--years', type=int, default=20, help='Years of history (default: 20)')
    parser.add_argument('--skip-fetch', action='store_true', help='Skip data fetching, use existing data')
    
    args = parser.parse_args()
    
    asyncio.run(train_for_zip(
        zip_code=args.zip_code,
        years=args.years,
        fetch_data=not args.skip_fetch
    ))
