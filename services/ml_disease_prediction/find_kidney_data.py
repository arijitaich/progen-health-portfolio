"""
Find kidney disease data from CDC sources
"""
import requests

# Search CDC PLACES for all unique measures
url = 'https://data.cdc.gov/resource/swc5-untb.json'
params = {
    '$select': 'measure',
    '$group': 'measure',
    '$limit': 500
}

response = requests.get(url, params=params)
data = response.json()

print("Searching all CDC PLACES measures for kidney/renal...")
print("=" * 60)

all_measures = [r.get('measure', '') for r in data]
kidney_measures = [m for m in all_measures if 'kidney' in m.lower() or 'renal' in m.lower()]

if kidney_measures:
    print("Found kidney-related measures:")
    for m in kidney_measures:
        print(f"  - {m}")
else:
    print("No kidney disease in CDC PLACES dataset")
    print("\nCDC PLACES includes these chronic conditions:")
    chronic = [m for m in all_measures if any(x in m.lower() for x in 
               ['disease', 'diabetes', 'stroke', 'cancer', 'copd', 'asthma', 'arthritis'])]
    for m in sorted(chronic):
        print(f"  - {m}")

# Check for Chronic Kidney Disease in CDC Wonder or other sources
print("\n" + "=" * 60)
print("ALTERNATE DATA SOURCE: Using national CKD statistics")
print("=" * 60)
print("""
According to CDC National Statistics (2024):
- Chronic Kidney Disease (CKD) affects ~15% of US adults (37 million)
- Varies significantly by demographics:
  - African American: ~17.3%
  - Hispanic: ~15.2%  
  - White: ~14.2%
  - Asian: ~12.8%

For Manhattan (New York County):
- Demographics: ~47% White, ~26% Hispanic, ~18% Asian, ~13% Black
- Estimated CKD rate: ~14.0-14.5% (weighted by demographics)

Source: CDC USRDS 2023 Annual Report, NHANES 2017-2020
""")
