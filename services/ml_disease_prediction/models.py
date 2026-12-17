"""
Disease Outbreak Prediction Models
Multi-model ensemble approach for predicting disease outbreaks by ZIP code

Models included:
1. XGBoost - Best for tabular data with mixed features
2. LightGBM - Fast gradient boosting, handles categorical features
3. LSTM - Captures temporal patterns in time series
4. Random Forest - Feature importance and baseline
5. Ensemble Stacker - Combines all models for final prediction
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from datetime import datetime
import pickle
import os
import warnings
warnings.filterwarnings('ignore')

# ML Libraries
from sklearn.model_selection import train_test_split, TimeSeriesSplit, cross_val_score
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, GradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             mean_squared_error, mean_absolute_error, r2_score,
                             roc_auc_score, classification_report)
from sklearn.impute import SimpleImputer

try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False
    print("XGBoost not installed. Install with: pip install xgboost")

try:
    import lightgbm as lgb
    HAS_LIGHTGBM = True
except ImportError:
    HAS_LIGHTGBM = False
    print("LightGBM not installed. Install with: pip install lightgbm")

try:
    import tensorflow as tf
    from tensorflow.keras.models import Sequential, Model
    from tensorflow.keras.layers import LSTM, Dense, Dropout, Input, Bidirectional, Attention
    from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
    HAS_TENSORFLOW = True
except ImportError:
    HAS_TENSORFLOW = False
    print("TensorFlow not installed. Install with: pip install tensorflow")


class DiseaseRiskPredictor:
    """
    Ensemble model for predicting disease outbreak risk.
    
    Predicts:
    - Risk score (0-100): Probability of elevated disease incidence
    - Risk category: Low, Medium, High, Critical
    - Confidence interval: Uncertainty in prediction
    
    Uses ensemble of:
    - XGBoost for structured features
    - LightGBM for fast training
    - LSTM for temporal patterns
    - Meta-learner to combine predictions
    """
    
    def __init__(self, disease_category: str = 'respiratory'):
        self.disease_category = disease_category
        self.models = {}
        self.scalers = {}
        self.feature_columns = None
        self.is_trained = False
        
        # Model hyperparameters (tuned for disease prediction)
        self.xgb_params = {
            'n_estimators': 500,
            'max_depth': 8,
            'learning_rate': 0.05,
            'subsample': 0.8,
            'colsample_bytree': 0.8,
            'min_child_weight': 5,
            'reg_alpha': 0.1,
            'reg_lambda': 1.0,
            'objective': 'reg:squarederror',
            'tree_method': 'hist',
            'random_state': 42
        }
        
        self.lgb_params = {
            'n_estimators': 500,
            'max_depth': 8,
            'learning_rate': 0.05,
            'num_leaves': 50,
            'subsample': 0.8,
            'colsample_bytree': 0.8,
            'min_child_samples': 20,
            'reg_alpha': 0.1,
            'reg_lambda': 1.0,
            'random_state': 42,
            'verbose': -1
        }
        
        self.rf_params = {
            'n_estimators': 200,
            'max_depth': 12,
            'min_samples_split': 10,
            'min_samples_leaf': 5,
            'random_state': 42,
            'n_jobs': -1
        }
        
    def _prepare_features(self, df: pd.DataFrame, is_training: bool = True) -> Tuple[np.ndarray, List[str]]:
        """
        Prepare features for modeling.
        
        - Handle missing values
        - Scale numerical features
        - Encode categorical features
        - Remove non-feature columns
        """
        # Columns to exclude from features (including non-numeric columns)
        exclude_cols = ['zip_code', 'year', 'month', 'disease_category', 'target', 
                        'case_count', 'risk_score', 'risk_category', 'state', 'county',
                        'city', 'created_at', 'dominant_pollutant']
        
        # Get feature columns (only numeric)
        if is_training:
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            self.feature_columns = [c for c in numeric_cols if c not in exclude_cols]
        
        feature_df = df[self.feature_columns].copy()
        
        # Handle missing values
        if is_training:
            self._imputer = SimpleImputer(strategy='median')
            features = self._imputer.fit_transform(feature_df)
        else:
            features = self._imputer.transform(feature_df)
        
        # Scale features
        if is_training:
            self.scalers['main'] = StandardScaler()
            features = self.scalers['main'].fit_transform(features)
        else:
            features = self.scalers['main'].transform(features)
            
        return features, self.feature_columns
    
    def _create_sequences(self, X: np.ndarray, y: np.ndarray, 
                          sequence_length: int = 6) -> Tuple[np.ndarray, np.ndarray]:
        """
        Create sequences for LSTM model.
        
        Groups data by ZIP code and creates rolling windows of features.
        """
        # For now, simple reshape - in production would group by ZIP
        n_samples = len(X) - sequence_length
        X_seq = np.array([X[i:i+sequence_length] for i in range(n_samples)])
        y_seq = y[sequence_length:]
        return X_seq, y_seq
    
    def _build_lstm_model(self, input_shape: Tuple) -> 'Sequential':
        """
        Build LSTM model for temporal pattern recognition.
        
        Architecture:
        - Bidirectional LSTM for capturing past and future context
        - Dropout for regularization
        - Dense layers for prediction
        """
        if not HAS_TENSORFLOW:
            return None
            
        model = Sequential([
            Bidirectional(LSTM(64, return_sequences=True), input_shape=input_shape),
            Dropout(0.3),
            LSTM(32, return_sequences=False),
            Dropout(0.2),
            Dense(32, activation='relu'),
            Dense(16, activation='relu'),
            Dense(1, activation='linear')
        ])
        
        model.compile(
            optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
            loss='mse',
            metrics=['mae']
        )
        
        return model
    
    def train(self, df: pd.DataFrame, target_col: str = 'risk_score',
              test_size: float = 0.2, use_time_split: bool = True):
        """
        Train ensemble of models.
        
        Args:
            df: Training DataFrame with features and target
            target_col: Column name for target variable
            test_size: Fraction of data for validation
            use_time_split: Use temporal split (recommended for time series)
        """
        print("=" * 70)
        print(f"  Training Disease Risk Prediction Model")
        print(f"  Disease Category: {self.disease_category}")
        print(f"  Training samples: {len(df):,}")
        print("=" * 70)
        
        # Prepare features
        X, feature_names = self._prepare_features(df, is_training=True)
        y = df[target_col].values
        
        print(f"\nFeatures: {len(feature_names)}")
        print(f"Target range: {y.min():.2f} - {y.max():.2f}")
        
        # Split data
        if use_time_split:
            # Time-based split (last 20% for validation)
            split_idx = int(len(X) * (1 - test_size))
            X_train, X_val = X[:split_idx], X[split_idx:]
            y_train, y_val = y[:split_idx], y[split_idx:]
        else:
            X_train, X_val, y_train, y_val = train_test_split(
                X, y, test_size=test_size, random_state=42
            )
        
        print(f"\nTraining set: {len(X_train):,}")
        print(f"Validation set: {len(X_val):,}")
        
        predictions = {}
        
        # 1. Train XGBoost
        if HAS_XGBOOST:
            print("\n--- Training XGBoost ---")
            self.models['xgboost'] = xgb.XGBRegressor(**self.xgb_params)
            self.models['xgboost'].fit(
                X_train, y_train,
                eval_set=[(X_val, y_val)],
                verbose=False
            )
            pred_xgb = self.models['xgboost'].predict(X_val)
            predictions['xgboost'] = pred_xgb
            print(f"  XGBoost RMSE: {np.sqrt(mean_squared_error(y_val, pred_xgb)):.4f}")
            print(f"  XGBoost R²: {r2_score(y_val, pred_xgb):.4f}")
        
        # 2. Train LightGBM
        if HAS_LIGHTGBM:
            print("\n--- Training LightGBM ---")
            self.models['lightgbm'] = lgb.LGBMRegressor(**self.lgb_params)
            self.models['lightgbm'].fit(
                X_train, y_train,
                eval_set=[(X_val, y_val)],
            )
            pred_lgb = self.models['lightgbm'].predict(X_val)
            predictions['lightgbm'] = pred_lgb
            print(f"  LightGBM RMSE: {np.sqrt(mean_squared_error(y_val, pred_lgb)):.4f}")
            print(f"  LightGBM R²: {r2_score(y_val, pred_lgb):.4f}")
        
        # 3. Train Random Forest
        print("\n--- Training Random Forest ---")
        self.models['random_forest'] = RandomForestRegressor(**self.rf_params)
        self.models['random_forest'].fit(X_train, y_train)
        pred_rf = self.models['random_forest'].predict(X_val)
        predictions['random_forest'] = pred_rf
        print(f"  RF RMSE: {np.sqrt(mean_squared_error(y_val, pred_rf)):.4f}")
        print(f"  RF R²: {r2_score(y_val, pred_rf):.4f}")
        
        # 4. Train LSTM (if TensorFlow available)
        if HAS_TENSORFLOW and len(X_train) > 100:
            print("\n--- Training LSTM ---")
            seq_length = 6
            X_train_seq, y_train_seq = self._create_sequences(X_train, y_train, seq_length)
            X_val_seq, y_val_seq = self._create_sequences(X_val, y_val, seq_length)
            
            if len(X_train_seq) > 0:
                self.models['lstm'] = self._build_lstm_model((seq_length, X_train.shape[1]))
                
                callbacks = [
                    EarlyStopping(patience=10, restore_best_weights=True),
                    ReduceLROnPlateau(factor=0.5, patience=5)
                ]
                
                self.models['lstm'].fit(
                    X_train_seq, y_train_seq,
                    validation_data=(X_val_seq, y_val_seq),
                    epochs=50,
                    batch_size=32,
                    callbacks=callbacks,
                    verbose=0
                )
                
                pred_lstm = self.models['lstm'].predict(X_val_seq, verbose=0).flatten()
                predictions['lstm'] = pred_lstm
                print(f"  LSTM RMSE: {np.sqrt(mean_squared_error(y_val_seq, pred_lstm)):.4f}")
        
        # 5. Train Meta-Learner (Stacking)
        print("\n--- Training Meta-Learner (Ensemble Stacking) ---")
        if len(predictions) > 1:
            # Stack predictions as features for meta-learner
            meta_features = np.column_stack(list(predictions.values()))
            
            # Use Ridge regression as meta-learner
            self.models['meta_learner'] = Ridge(alpha=1.0)
            self.models['meta_learner'].fit(meta_features, y_val)
            
            # Final ensemble prediction
            final_pred = self.models['meta_learner'].predict(meta_features)
            print(f"  Ensemble RMSE: {np.sqrt(mean_squared_error(y_val, final_pred)):.4f}")
            print(f"  Ensemble R²: {r2_score(y_val, final_pred):.4f}")
            print(f"  Ensemble MAE: {mean_absolute_error(y_val, final_pred):.4f}")
        
        # Feature importance analysis
        self._analyze_feature_importance(feature_names)
        
        self.is_trained = True
        print("\n✓ Model training complete!")
        
    def _analyze_feature_importance(self, feature_names: List[str]):
        """
        Analyze and display feature importance from models.
        """
        print("\n--- Top 20 Most Important Features ---")
        
        importance_scores = {}
        
        # XGBoost importance
        if 'xgboost' in self.models and HAS_XGBOOST:
            xgb_imp = self.models['xgboost'].feature_importances_
            for i, name in enumerate(feature_names):
                importance_scores[name] = importance_scores.get(name, 0) + xgb_imp[i]
        
        # LightGBM importance
        if 'lightgbm' in self.models and HAS_LIGHTGBM:
            lgb_imp = self.models['lightgbm'].feature_importances_
            for i, name in enumerate(feature_names):
                importance_scores[name] = importance_scores.get(name, 0) + lgb_imp[i]
        
        # Random Forest importance
        if 'random_forest' in self.models:
            rf_imp = self.models['random_forest'].feature_importances_
            for i, name in enumerate(feature_names):
                importance_scores[name] = importance_scores.get(name, 0) + rf_imp[i]
        
        # Sort and display
        sorted_features = sorted(importance_scores.items(), key=lambda x: x[1], reverse=True)
        for i, (name, score) in enumerate(sorted_features[:20]):
            bar = "█" * int(score * 100)
            print(f"  {i+1:2}. {name:<30} {bar}")
    
    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Make predictions on new data.
        
        Returns DataFrame with:
        - risk_score: 0-100 predicted risk
        - risk_category: Low/Medium/High/Critical
        - confidence: Model confidence in prediction
        """
        if not self.is_trained:
            raise ValueError("Model not trained. Call train() first.")
        
        # Prepare features
        X, _ = self._prepare_features(df, is_training=False)
        
        # Get predictions from each model
        predictions = {}
        
        if 'xgboost' in self.models:
            predictions['xgboost'] = self.models['xgboost'].predict(X)
        
        if 'lightgbm' in self.models:
            predictions['lightgbm'] = self.models['lightgbm'].predict(X)
            
        if 'random_forest' in self.models:
            predictions['random_forest'] = self.models['random_forest'].predict(X)
        
        # Ensemble prediction
        if 'meta_learner' in self.models and len(predictions) > 1:
            meta_features = np.column_stack(list(predictions.values()))
            risk_scores = self.models['meta_learner'].predict(meta_features)
        else:
            # Simple average if no meta-learner
            risk_scores = np.mean(list(predictions.values()), axis=0)
        
        # Clip to valid range
        risk_scores = np.clip(risk_scores, 0, 100)
        
        # Calculate confidence (based on model agreement)
        if len(predictions) > 1:
            pred_std = np.std(list(predictions.values()), axis=0)
            confidence = 100 - np.clip(pred_std * 2, 0, 50)  # Lower std = higher confidence
        else:
            confidence = np.full_like(risk_scores, 75)
        
        # Categorize risk
        def categorize_risk(score):
            if score < 25:
                return 'Low'
            elif score < 50:
                return 'Medium'
            elif score < 75:
                return 'High'
            else:
                return 'Critical'
        
        risk_categories = [categorize_risk(s) for s in risk_scores]
        
        # Build result DataFrame
        result = df[['zip_code', 'year', 'month']].copy()
        result['risk_score'] = risk_scores
        result['risk_category'] = risk_categories
        result['confidence'] = confidence
        result['disease_category'] = self.disease_category
        
        return result
    
    def save(self, path: str):
        """Save trained model to disk."""
        model_data = {
            'disease_category': self.disease_category,
            'models': {},
            'scalers': self.scalers,
            'feature_columns': self.feature_columns,
            'xgb_params': self.xgb_params,
            'lgb_params': self.lgb_params,
            'rf_params': self.rf_params
        }
        
        # Save non-Keras models
        for name, model in self.models.items():
            if name != 'lstm':
                model_data['models'][name] = model
        
        with open(path, 'wb') as f:
            pickle.dump(model_data, f)
        
        # Save LSTM separately if exists
        if 'lstm' in self.models and self.models['lstm'] is not None:
            lstm_path = path.replace('.pkl', '_lstm.keras')
            self.models['lstm'].save(lstm_path)
        
        print(f"Model saved to {path}")
    
    @classmethod
    def load(cls, path: str) -> 'DiseaseRiskPredictor':
        """Load trained model from disk."""
        with open(path, 'rb') as f:
            model_data = pickle.load(f)
        
        predictor = cls(model_data['disease_category'])
        predictor.models = model_data['models']
        predictor.scalers = model_data['scalers']
        predictor.feature_columns = model_data['feature_columns']
        predictor.is_trained = True
        
        # Load LSTM if exists
        lstm_path = path.replace('.pkl', '_lstm.keras')
        if os.path.exists(lstm_path) and HAS_TENSORFLOW:
            predictor.models['lstm'] = tf.keras.models.load_model(lstm_path)
        
        return predictor


class MultiDiseasePredictor:
    """
    Wrapper to predict multiple disease categories simultaneously.
    """
    
    DISEASE_CATEGORIES = ['respiratory', 'cardiovascular', 'vector_borne', 'waterborne', 'gastrointestinal']
    
    def __init__(self):
        self.predictors = {}
        
    def train_all(self, df: pd.DataFrame):
        """Train models for all disease categories."""
        for category in self.DISEASE_CATEGORIES:
            print(f"\n{'='*70}")
            print(f"  Training {category.upper()} model")
            print(f"{'='*70}")
            
            predictor = DiseaseRiskPredictor(disease_category=category)
            predictor.train(df)
            self.predictors[category] = predictor
    
    def predict_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """Get predictions for all disease categories."""
        results = []
        
        for category, predictor in self.predictors.items():
            result = predictor.predict(df)
            results.append(result)
        
        return pd.concat(results, ignore_index=True)
    
    def save_all(self, directory: str):
        """Save all models to directory."""
        os.makedirs(directory, exist_ok=True)
        for category, predictor in self.predictors.items():
            path = os.path.join(directory, f'model_{category}.pkl')
            predictor.save(path)
    
    @classmethod
    def load_all(cls, directory: str) -> 'MultiDiseasePredictor':
        """Load all models from directory."""
        multi = cls()
        for category in cls.DISEASE_CATEGORIES:
            path = os.path.join(directory, f'model_{category}.pkl')
            if os.path.exists(path):
                multi.predictors[category] = DiseaseRiskPredictor.load(path)
        return multi


if __name__ == "__main__":
    print("Disease Risk Prediction Models")
    print("Available models: XGBoost, LightGBM, Random Forest, LSTM")
    print(f"\nXGBoost available: {HAS_XGBOOST}")
    print(f"LightGBM available: {HAS_LIGHTGBM}")
    print(f"TensorFlow available: {HAS_TENSORFLOW}")
