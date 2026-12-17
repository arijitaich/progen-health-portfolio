"""Quick test of chronic disease training service."""

import asyncio
import os
import sys

from chronic_disease_training import OnDemandChronicDiseaseService

async def test():
    service = OnDemandChronicDiseaseService()
    
    print("Testing Gemini connection...")
    if service.gemini_client:
        print("  ✓ Gemini client initialized")
    else:
        print("  ✗ ERROR: Gemini client not available")
        print("    Check GEMINI_API_KEY environment variable")
        return
    
    # Fetch data for ZIP 10001
    print("\nFetching chronic disease history for ZIP 10001...")
    print("(This may take 30-60 seconds for Gemini web search)\n")
    
    result = await service.fetch_chronic_disease_history("10001", years=20)
    
    if "error" in result:
        print(f"Error: {result['error']}")
    else:
        print(f"Status: {result.get('status')}")
        print(f"Records stored: {result.get('records_stored')}")
        print(f"County: {result.get('county')}, {result.get('state')}")
        print(f"Year range: {result.get('year_range')}")
        print(f"Sources: {result.get('sources')}")

if __name__ == "__main__":
    asyncio.run(test())
