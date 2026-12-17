import httpx
import asyncio
import json

async def test_enrichment():
    url = "http://localhost:8002/api/v1/enrich-patient-comprehensive"
    data = {
        "zip_code": "10001",
        "age": 45,
        "gender": "Male",
        "chronic_conditions": ["Hypertension"],
        "current_medications": ["Lisinopril"],
        "insurance_type": "Private"
    }
    
    print(f"Sending request to {url}...")
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=data)
            print(f"Status Code: {response.status_code}")
            if response.status_code != 200:
                print(f"Error: {response.text}")
            else:
                print("Success!")
                print(json.dumps(response.json(), indent=2)[:500] + "...")
    except Exception as e:
        print(f"Request failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_enrichment())
