"""
Disease Outbreak Prediction Service

Main service that orchestrates:
1. Feature engineering
2. Model training
3. Prediction generation
4. Risk alerting

This is the entry point for the ML prediction pipeline.
"""
import sqlite3
import pandas as pd
import numpy as np
import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from .feature_engineering import FeatureEngineer
from .models import DiseaseRiskPredictor, MultiDiseasePredictor
from .training_data_generator import TrainingDataGenerator


class DiseasePredictionService:
    """
    Main service for disease outbreak prediction.
    
    Provides methods to:
    - Train models on historical data
    - Generate predictions for any ZIP code
    - Identify high-risk areas
    - Generate alerts for insurers
    """
    
    def __init__(self, db_path: str, model_dir: str = None):
        """
        Initialize the prediction service.
        
        Args:
            db_path: Path to SQLite database with environmental data
            model_dir: Directory to store trained models
        """
        self.db_path = db_path
        self.model_dir = model_dir or os.path.join(os.path.dirname(__file__), 'models')
        os.makedirs(self.model_dir, exist_ok=True)
        
        self.conn = sqlite3.connect(db_path)
        self.feature_engineer = FeatureEngineer(db_path)
        self.multi_predictor = None
        
        # Disease categories we predict
        self.disease_categories = [
            'respiratory', 'cardiovascular', 'vector_borne', 
            'waterborne', 'gastrointestinal'
        ]
    
    def train_models(self, 
                     start_year: int = 2015,
                     end_year: int = 2024,
                     sample_zip_count: Optional[int] = None,
                     save_models: bool = True) -> Dict:
        """
        Train all disease prediction models.
        
        Args:
            start_year: Start year for training data
            end_year: End year for training data
            sample_zip_count: Number of ZIPs to use (None = all)
            save_models: Whether to save trained models
            
        Returns:
            Dictionary with training results
        """
        print("=" * 80)
        print("  DISEASE OUTBREAK PREDICTION MODEL TRAINING")
        print("=" * 80)
        print(f"\nDatabase: {self.db_path}")
        print(f"Model Directory: {self.model_dir}")
        print(f"Training Period: {start_year} - {end_year}")
        
        # Generate training data
        print("\n" + "=" * 80)
        print("  STEP 1: Generating Training Data")
        print("=" * 80)
        
        generator = TrainingDataGenerator(self.db_path)
        training_data = generator.generate_training_data(
            start_year=start_year,
            end_year=end_year,
            sample_zip_count=sample_zip_count,
            disease_categories=self.disease_categories
        )
        generator.close()
        
        results = {
            'training_samples': len(training_data),
            'zip_codes': training_data['zip_code'].nunique(),
            'models': {}
        }
        
        # Train individual models for each disease category
        print("\n" + "=" * 80)
        print("  STEP 2: Training Models")
        print("=" * 80)
        
        self.multi_predictor = MultiDiseasePredictor()
        
        for category in self.disease_categories:
            print(f"\n{'='*70}")
            print(f"  Training {category.upper()} Model")
            print(f"{'='*70}")
            
            # Filter data for this category
            cat_data = training_data[training_data['disease_category'] == category].copy()
            
            if len(cat_data) < 100:
                print(f"  ⚠ Insufficient data for {category} ({len(cat_data)} samples)")
                continue
            
            # Create and train predictor
            predictor = DiseaseRiskPredictor(disease_category=category)
            predictor.train(cat_data, target_col='risk_score')
            
            self.multi_predictor.predictors[category] = predictor
            
            results['models'][category] = {
                'samples': len(cat_data),
                'trained': True
            }
        
        # Save models if requested
        if save_models:
            print("\n" + "=" * 80)
            print("  STEP 3: Saving Models")
            print("=" * 80)
            
            self.multi_predictor.save_all(self.model_dir)
            print(f"  ✓ Models saved to {self.model_dir}")
        
        results['training_complete'] = True
        results['model_dir'] = self.model_dir
        
        print("\n" + "=" * 80)
        print("  TRAINING COMPLETE")
        print("=" * 80)
        
        return results
    
    def load_models(self) -> bool:
        """
        Load trained models from disk.
        
        Returns:
            True if models loaded successfully
        """
        try:
            self.multi_predictor = MultiDiseasePredictor.load_all(self.model_dir)
            print(f"Loaded {len(self.multi_predictor.predictors)} models from {self.model_dir}")
            return True
        except Exception as e:
            print(f"Failed to load models: {e}")
            return False
    
    def predict_risk(self,
                     zip_codes: List[str],
                     target_year: int,
                     target_month: int,
                     categories: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Predict disease risk for specified ZIP codes and time period.
        
        Args:
            zip_codes: List of ZIP codes to predict
            target_year: Year to predict
            target_month: Month to predict
            categories: Disease categories to predict (None = all)
            
        Returns:
            DataFrame with predictions
        """
        if self.multi_predictor is None:
            if not self.load_models():
                raise ValueError("No trained models available. Call train_models() first.")
        
        if categories is None:
            categories = self.disease_categories
        
        # Build feature vectors for each ZIP
        generator = TrainingDataGenerator(self.db_path)
        
        # Get the latest available data for prediction
        prediction_data = generator.generate_training_data(
            start_year=target_year,
            end_year=target_year,
            sample_zip_count=None,
            disease_categories=categories
        )
        
        # Filter to requested ZIPs and month
        prediction_data = prediction_data[
            (prediction_data['zip_code'].isin(zip_codes)) &
            (prediction_data['month'] == target_month)
        ]
        
        generator.close()
        
        # Generate predictions
        all_predictions = []
        
        for category in categories:
            if category not in self.multi_predictor.predictors:
                continue
            
            cat_data = prediction_data[prediction_data['disease_category'] == category]
            if len(cat_data) == 0:
                continue
            
            predictor = self.multi_predictor.predictors[category]
            predictions = predictor.predict(cat_data)
            all_predictions.append(predictions)
        
        if not all_predictions:
            return pd.DataFrame()
        
        return pd.concat(all_predictions, ignore_index=True)
    
    def predict_next_months(self,
                            zip_codes: List[str],
                            months_ahead: int = 3) -> pd.DataFrame:
        """
        Predict risk for the next N months.
        
        Args:
            zip_codes: ZIP codes to predict
            months_ahead: How many months ahead to predict
            
        Returns:
            DataFrame with predictions for each month
        """
        today = datetime.now()
        predictions = []
        
        for i in range(1, months_ahead + 1):
            future_date = today + timedelta(days=30 * i)
            
            pred = self.predict_risk(
                zip_codes=zip_codes,
                target_year=future_date.year,
                target_month=future_date.month
            )
            
            if len(pred) > 0:
                pred['prediction_month'] = i
                pred['prediction_date'] = future_date.strftime('%Y-%m')
                predictions.append(pred)
        
        if not predictions:
            return pd.DataFrame()
        
        return pd.concat(predictions, ignore_index=True)
    
    def get_high_risk_zips(self,
                           target_year: int,
                           target_month: int,
                           risk_threshold: float = 75,
                           category: Optional[str] = None,
                           top_n: int = 100) -> pd.DataFrame:
        """
        Identify ZIP codes with highest predicted risk.
        
        Args:
            target_year: Year to analyze
            target_month: Month to analyze
            risk_threshold: Minimum risk score to include
            category: Specific disease category (None = all)
            top_n: Maximum results to return
            
        Returns:
            DataFrame of high-risk ZIPs sorted by risk score
        """
        # Get all ZIP codes
        query = "SELECT DISTINCT zip_code FROM zip_geographic_info"
        all_zips = pd.read_sql_query(query, self.conn)['zip_code'].tolist()
        
        # Predict for all ZIPs
        categories = [category] if category else self.disease_categories
        
        predictions = self.predict_risk(
            zip_codes=all_zips,
            target_year=target_year,
            target_month=target_month,
            categories=categories
        )
        
        # Filter high-risk
        high_risk = predictions[predictions['risk_score'] >= risk_threshold]
        high_risk = high_risk.sort_values('risk_score', ascending=False)
        
        return high_risk.head(top_n)
    
    def generate_insurer_report(self,
                                insurer_zip_codes: List[str],
                                months_ahead: int = 3) -> Dict:
        """
        Generate comprehensive risk report for an insurer's member ZIP codes.
        
        Args:
            insurer_zip_codes: ZIP codes where insurer has members
            months_ahead: Months to predict
            
        Returns:
            Report dictionary with risk analysis
        """
        report = {
            'generated_at': datetime.now().isoformat(),
            'zip_codes_analyzed': len(insurer_zip_codes),
            'prediction_months': months_ahead,
            'risk_summary': {},
            'high_risk_alerts': [],
            'category_analysis': {},
            'recommendations': []
        }
        
        # Get predictions
        predictions = self.predict_next_months(insurer_zip_codes, months_ahead)
        
        if len(predictions) == 0:
            report['error'] = "No predictions available"
            return report
        
        # Overall risk summary
        report['risk_summary'] = {
            'average_risk': predictions['risk_score'].mean(),
            'max_risk': predictions['risk_score'].max(),
            'critical_count': len(predictions[predictions['risk_category'] == 'Critical']),
            'high_count': len(predictions[predictions['risk_category'] == 'High']),
            'medium_count': len(predictions[predictions['risk_category'] == 'Medium']),
            'low_count': len(predictions[predictions['risk_category'] == 'Low'])
        }
        
        # Category-specific analysis
        for category in self.disease_categories:
            cat_pred = predictions[predictions['disease_category'] == category]
            if len(cat_pred) > 0:
                report['category_analysis'][category] = {
                    'average_risk': cat_pred['risk_score'].mean(),
                    'max_risk': cat_pred['risk_score'].max(),
                    'trend': 'increasing' if cat_pred.groupby('prediction_month')['risk_score'].mean().is_monotonic_increasing else 'stable'
                }
        
        # High-risk alerts
        critical_preds = predictions[predictions['risk_score'] >= 75]
        for _, row in critical_preds.iterrows():
            report['high_risk_alerts'].append({
                'zip_code': row['zip_code'],
                'disease_category': row['disease_category'],
                'risk_score': round(row['risk_score'], 1),
                'prediction_month': row.get('prediction_date', 'N/A'),
                'confidence': round(row.get('confidence', 75), 1)
            })
        
        # Generate recommendations
        if report['risk_summary']['critical_count'] > 0:
            report['recommendations'].append(
                "URGENT: Deploy preventive care outreach to critical-risk areas"
            )
        
        if report['category_analysis'].get('respiratory', {}).get('trend') == 'increasing':
            report['recommendations'].append(
                "Respiratory risk increasing - ensure flu vaccine availability"
            )
        
        if report['category_analysis'].get('vector_borne', {}).get('average_risk', 0) > 50:
            report['recommendations'].append(
                "Elevated vector-borne disease risk - promote tick/mosquito prevention"
            )
        
        return report
    
    def get_zip_risk_profile(self, zip_code: str) -> Dict:
        """
        Get detailed risk profile for a single ZIP code.
        
        Returns current and predicted risk across all disease categories.
        """
        today = datetime.now()
        
        profile = {
            'zip_code': zip_code,
            'generated_at': datetime.now().isoformat(),
            'current_risks': {},
            'predicted_risks': {},
            'environmental_factors': {},
            'demographics': {}
        }
        
        # Get current month predictions
        current_pred = self.predict_risk(
            zip_codes=[zip_code],
            target_year=today.year,
            target_month=today.month
        )
        
        for _, row in current_pred.iterrows():
            profile['current_risks'][row['disease_category']] = {
                'risk_score': round(row['risk_score'], 1),
                'category': row['risk_category'],
                'confidence': round(row.get('confidence', 75), 1)
            }
        
        # Get future predictions
        future_pred = self.predict_next_months([zip_code], months_ahead=6)
        
        for category in self.disease_categories:
            cat_pred = future_pred[future_pred['disease_category'] == category]
            if len(cat_pred) > 0:
                profile['predicted_risks'][category] = [
                    {
                        'month': row.get('prediction_date', 'N/A'),
                        'risk_score': round(row['risk_score'], 1)
                    }
                    for _, row in cat_pred.iterrows()
                ]
        
        # Get environmental factors
        env_query = """
            SELECT 
                c.avg_temp, c.precipitation,
                a.aqi, a.pm25, a.ozone
            FROM climate_data c
            LEFT JOIN air_quality_data a ON c.zip_code = a.zip_code 
                AND c.year = a.year AND c.month = a.month
            WHERE c.zip_code = ? AND c.year = ? AND c.month = ?
        """
        
        env_data = pd.read_sql_query(
            env_query, self.conn, 
            params=[zip_code, today.year, today.month]
        )
        
        if len(env_data) > 0:
            row = env_data.iloc[0]
            profile['environmental_factors'] = {
                'temperature': row.get('avg_temp'),
                'precipitation': row.get('precipitation'),
                'aqi': row.get('aqi'),
                'pm25': row.get('pm25'),
                'ozone': row.get('ozone')
            }
        
        # Get demographics
        demo_query = """
            SELECT city, state, county, population, median_income,
                   poverty_rate, pct_under_18, pct_65_plus
            FROM zip_geographic_info
            WHERE zip_code = ?
        """
        
        demo_data = pd.read_sql_query(demo_query, self.conn, params=[zip_code])
        
        if len(demo_data) > 0:
            row = demo_data.iloc[0]
            profile['demographics'] = {
                'city': row.get('city'),
                'state': row.get('state'),
                'county': row.get('county'),
                'population': row.get('population'),
                'median_income': row.get('median_income'),
                'poverty_rate': row.get('poverty_rate'),
                'pct_under_18': row.get('pct_under_18'),
                'pct_65_plus': row.get('pct_65_plus')
            }
        
        return profile
    
    def close(self):
        """Close database connection."""
        self.conn.close()


def main():
    """Main function to demonstrate the prediction service."""
    import sys
    
    # Database path
    db_path = os.path.join(
        os.path.dirname(__file__), '..', '..', 
        'insurer-platform', 'progen_adherence.db'
    )
    db_path = os.path.abspath(db_path)
    
    print("Disease Outbreak Prediction Service")
    print("=" * 60)
    print(f"Database: {db_path}")
    
    # Initialize service
    service = DiseasePredictionService(db_path)
    
    # Train models (with small sample for demo)
    print("\n--- Training Models ---")
    results = service.train_models(
        start_year=2020,
        end_year=2024,
        sample_zip_count=500  # Small sample for demo
    )
    
    print("\nTraining Results:")
    print(json.dumps(results, indent=2, default=str))
    
    # Generate sample predictions
    print("\n--- Sample Predictions ---")
    sample_zips = ['10001', '90210', '33139', '60601', '75001']
    
    for zip_code in sample_zips:
        profile = service.get_zip_risk_profile(zip_code)
        print(f"\n{zip_code} ({profile['demographics'].get('city', 'Unknown')}):")
        for cat, risk in profile['current_risks'].items():
            print(f"  {cat}: {risk['risk_score']} ({risk['category']})")
    
    service.close()


if __name__ == "__main__":
    main()
