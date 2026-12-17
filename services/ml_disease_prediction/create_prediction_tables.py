"""
Create prediction storage tables and add storage functionality
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'insurer-platform', 'progen_adherence.db'
)

def create_prediction_tables():
    """Create tables to store disease predictions"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Table for storing disease predictions
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS disease_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code TEXT NOT NULL,
            disease TEXT NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            predicted_cases REAL,
            population INTEGER,
            incidence_rate_per_100k REAL,
            risk_level TEXT,
            ci_lower REAL,
            ci_upper REAL,
            demographic_risk_score REAL,
            model_version TEXT,
            prediction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(zip_code, disease, year, month, model_version)
        )
    ''')
    
    # Table for storing annual summaries
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS disease_predictions_annual (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code TEXT NOT NULL,
            disease TEXT NOT NULL,
            year INTEGER NOT NULL,
            annual_cases REAL,
            annual_rate_per_100k REAL,
            population INTEGER,
            risk_level TEXT,
            peak_month INTEGER,
            peak_cases REAL,
            low_month INTEGER,
            low_cases REAL,
            model_version TEXT,
            prediction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(zip_code, disease, year, model_version)
        )
    ''')
    
    # Table for storing ZIP-level forecast summaries
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS zip_forecast_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zip_code TEXT NOT NULL,
            year INTEGER NOT NULL,
            population INTEGER,
            total_predicted_cases REAL,
            total_rate_per_100k REAL,
            diseases_tracked INTEGER,
            highest_risk_month INTEGER,
            highest_risk_cases REAL,
            lowest_risk_month INTEGER,
            lowest_risk_cases REAL,
            poverty_risk_multiplier REAL,
            education_protection REAL,
            density_risk_multiplier REAL,
            income_risk_multiplier REAL,
            combined_risk_score REAL,
            model_version TEXT,
            prediction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(zip_code, year, model_version)
        )
    ''')
    
    # Create indexes for faster queries
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_predictions_zip ON disease_predictions(zip_code)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_predictions_disease ON disease_predictions(disease)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_predictions_year_month ON disease_predictions(year, month)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_annual_zip ON disease_predictions_annual(zip_code)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_annual_year ON disease_predictions_annual(year)')
    
    conn.commit()
    conn.close()
    print("[DB] Created prediction storage tables")


def list_tables():
    """List all tables in database"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = cursor.fetchall()
    conn.close()
    return [t[0] for t in tables]


if __name__ == '__main__':
    print(f"Database: {DB_PATH}")
    print("\nExisting tables:")
    for t in list_tables():
        print(f"  - {t}")
    
    print("\nCreating prediction tables...")
    create_prediction_tables()
    
    print("\nTables after creation:")
    for t in list_tables():
        print(f"  - {t}")
