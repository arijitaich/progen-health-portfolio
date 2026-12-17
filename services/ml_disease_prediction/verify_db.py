"""Verify predictions stored in database"""
from pathlib import Path
import sqlite3
import pandas as pd

DB = str(Path(__file__).resolve().parents[2] / "insurer-platform/progen_adherence.db")
conn = sqlite3.connect(DB)

print('=' * 80)
print('  DATABASE VERIFICATION')
print('=' * 80)

# Check monthly predictions
df = pd.read_sql_query('SELECT COUNT(*) as count FROM disease_predictions', conn)
print(f'\nMonthly Predictions: {df.iloc[0]["count"]} records')

# Show sample
print('\nSample Monthly Predictions (Jan 2026):')
df = pd.read_sql_query('''
    SELECT disease, month, predicted_cases, incidence_rate_per_100k, risk_level
    FROM disease_predictions 
    WHERE zip_code = "10001" AND year = 2026 AND month = 1
    ORDER BY incidence_rate_per_100k DESC
''', conn)
print(df.to_string(index=False))

# Check annual predictions
print('\n' + '=' * 80)
df = pd.read_sql_query('SELECT COUNT(*) as count FROM disease_predictions_annual', conn)
print(f'Annual Predictions: {df.iloc[0]["count"]} records')

# Show annual
print('\nAnnual Predictions:')
df = pd.read_sql_query('''
    SELECT disease, annual_cases, annual_rate_per_100k, risk_level, peak_month
    FROM disease_predictions_annual 
    WHERE zip_code = "10001" AND year = 2026
    ORDER BY annual_rate_per_100k DESC
''', conn)
print(df.to_string(index=False))

# Check summary
print('\n' + '=' * 80)
print('ZIP Forecast Summary:')
df = pd.read_sql_query('SELECT * FROM zip_forecast_summary WHERE zip_code = "10001"', conn)
cols_to_show = ['zip_code', 'year', 'population', 'total_predicted_cases', 
                'total_rate_per_100k', 'diseases_tracked', 'highest_risk_month',
                'highest_risk_cases', 'combined_risk_score', 'model_version']
for col in cols_to_show:
    if col in df.columns:
        print(f'  {col}: {df.iloc[0][col]}')

conn.close()
