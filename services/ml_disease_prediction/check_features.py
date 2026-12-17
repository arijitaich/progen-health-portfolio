"""Check features being used in trained models."""
import pickle

with open(r'trained_models\chronic\10001_diabetes_chronic.pkl', 'rb') as f:
    m = pickle.load(f)

print(f"Total features: {len(m['features'])}")
print("\nFeatures used:")
for i, feat in enumerate(m['features'], 1):
    print(f"  {i:2}. {feat}")

print("\n" + "="*60)
print("FEATURE CATEGORIES:")
print("="*60)

climate = [f for f in m['features'] if any(x in f for x in ['temp', 'precip', 'hdd', 'cdd', 'freezing', 'hot', 'climate'])]
air = [f for f in m['features'] if any(x in f for x in ['aqi', 'pm25', 'ozone', 'no2', 'co', 'air', 'unhealthy', 'hazardous', 'good', 'moderate', 'sensitive'])]
water = [f for f in m['features'] if any(x in f for x in ['water', 'station', 'stream', 'well', 'lake'])]
census = [f for f in m['features'] if any(x in f for x in ['population', 'income', 'poverty', 'bachelor', 'rent', 'owner', 'white', 'black', 'hispanic', 'vehicle', 'socio'])]
temporal = [f for f in m['features'] if any(x in f for x in ['year', 'decade', 'lag', 'rolling', 'trend'])]
derived = [f for f in m['features'] if any(x in f for x in ['stress', 'risk', 'env_health'])]

print(f"\nClimate features ({len(climate)}): {climate}")
print(f"\nAir Quality features ({len(air)}): {air}")
print(f"\nWater Quality features ({len(water)}): {water}")
print(f"\nCensus/Demographics ({len(census)}): {census}")
print(f"\nTemporal features ({len(temporal)}): {temporal}")
print(f"\nDerived/Combined features ({len(derived)}): {derived}")
