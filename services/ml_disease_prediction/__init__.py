"""
ML Disease Prediction Package

Provides enterprise-grade machine learning models for predicting disease outbreaks
based on environmental data (climate, air quality, water quality).

Key Components:
- FeatureEngineer: Extracts and transforms features from environmental data
- DiseaseRiskPredictor: Single disease category prediction model
- MultiDiseasePredictor: Ensemble model for all disease categories
- TrainingDataGenerator: Generates training data using epidemiological models
- DiseasePredictionService: Main service orchestrating the prediction pipeline

Example Usage:
    from ml_disease_prediction import DiseasePredictionService
    
    service = DiseasePredictionService(db_path='path/to/database.db')
    service.train_models(start_year=2015, end_year=2024)
    
    # Predict for specific ZIP codes
    predictions = service.predict_risk(['10001', '90210'], 2025, 6)
    
    # Generate insurer report
    report = service.generate_insurer_report(['10001', '10002', '10003'])
"""

from .feature_engineering import FeatureEngineer
from .models import DiseaseRiskPredictor, MultiDiseasePredictor
from .training_data_generator import TrainingDataGenerator, DISEASE_ENV_CORRELATIONS
from .prediction_service import DiseasePredictionService

__all__ = [
    'FeatureEngineer',
    'DiseaseRiskPredictor',
    'MultiDiseasePredictor',
    'TrainingDataGenerator',
    'DiseasePredictionService',
    'DISEASE_ENV_CORRELATIONS'
]

__version__ = '1.0.0'