import asyncio
import os
import yaml
from services.data_enrichment import DataEnrichmentService
from dotenv import load_dotenv

load_dotenv()

async def test_service():
    with open("config.yaml", "r") as f:
        config = yaml.safe_load(f)
    
    service = DataEnrichmentService(config)
    
    print("Testing get_census_data...")
    try:
        data = await service.get_census_data("10001")
        print("Census Data:", list(data.keys()))
    except Exception as e:
        print(f"Census Data Failed: {e}")

    print("\nTesting get_live_intelligence...")
    try:
        patient_data = {
            "zip_code": "10001",
            "age": 45,
            "chronic_conditions": ["Hypertension"],
            "current_medications": ["Lisinopril"]
        }
        live_data = await service.get_live_intelligence(patient_data)
        print("Live Data:", live_data)
    except Exception as e:
        print(f"Live Data Failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_service())

if __name__ == "__main__":
    asyncio.run(test_service())
