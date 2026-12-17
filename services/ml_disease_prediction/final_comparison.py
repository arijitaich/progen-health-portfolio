"""Compare ML predictions vs CDC actual data."""
import requests

# Get CDC actual data for Manhattan (New York County)
url = "https://data.cdc.gov/resource/swc5-untb.json"
params = {
    "stateabbr": "NY",
    "locationname": "New York",
    "category": "Health Outcomes",
    "datavaluetypeid": "CrdPrv",
    "$limit": 100
}

response = requests.get(url, params=params, timeout=30)
data = response.json()

# Map CDC to our diseases
disease_map = {
    "Diagnosed diabetes among adults": "diabetes",
    "Coronary heart disease among adults": "heart_disease",
    "Obesity among adults": "obesity",
    "Chronic obstructive pulmonary disease among adults": "copd",
    "Depression among adults": "depression",
    "Stroke among adults": "stroke",
    "Chronic kidney disease among adults": "kidney_disease",
    "Current asthma among adults": "asthma",
    "High blood pressure among adults": "hypertension",
    "Cancer (excluding skin cancer) among adults": "cancer",
}

cdc = {}
for r in data:
    measure = r.get("measure", "")
    value = r.get("data_value")
    if measure in disease_map and value:
        cdc[disease_map[measure]] = float(value)

# Our ML predictions for 2023
ml = {
    "diabetes": 11.2,
    "heart_disease": 5.9,
    "obesity": 26.4,
    "copd": 5.3,
    "depression": 19.0,
    "stroke": 3.2,
    "kidney_disease": 11.3,
    "asthma": 9.3,
    "hypertension": 31.9,
    "cancer": 5.2,
}

print("=" * 90)
print("  ML PREDICTIONS vs CDC ACTUAL DATA (Manhattan/New York County, 2023)")
print("=" * 90)
print()
print(f"{'Disease':<20} {'ML Prediction':>15} {'CDC Actual':>15} {'Difference':>12} {'Accuracy':>12}")
print("-" * 90)

total_error = 0
count = 0
close_count = 0

for disease in sorted(cdc.keys()):
    pred = ml.get(disease, 0)
    actual = cdc.get(disease, 0)
    diff = pred - actual
    
    if actual > 0:
        error_pct = abs(diff) / actual * 100
        total_error += error_pct
        count += 1
        
        if error_pct < 10:
            grade = "✓ EXCELLENT"
            close_count += 1
        elif error_pct < 20:
            grade = "✓ GOOD"
            close_count += 1
        elif error_pct < 30:
            grade = "~ OK"
        else:
            grade = "✗ OFF"
        
        print(f"{disease:<20} {pred:>14.1f}% {actual:>14.1f}% {diff:>+11.1f}% {grade:>12}")

print("-" * 90)
avg_error = total_error / count if count > 0 else 0
print(f"{'AVERAGE ERROR:':<20} {avg_error:>57.1f}%")
print()

print(f"  Diseases within 20% of actual: {close_count}/{count}")
print()

if avg_error < 15:
    print("  🎯 VERDICT: PREDICTIONS ARE CLOSE TO ACTUAL CDC DATA!")
elif avg_error < 25:
    print("  ✓ VERDICT: PREDICTIONS ARE REASONABLY ACCURATE")
else:
    print("  ⚠ VERDICT: PREDICTIONS NEED IMPROVEMENT")
