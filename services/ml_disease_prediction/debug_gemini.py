"""Debug Gemini response for chronic disease data."""

import asyncio
import os
import json
from google import genai
from google.genai import types

async def test():
    api_key = os.environ.get('GEMINI_API_KEY')
    if not api_key:
        print("ERROR: GEMINI_API_KEY not set")
        return
    
    client = genai.Client(api_key=api_key)
    
    # Simplified prompt
    prompt = """Search for chronic disease prevalence data for ZIP code 10001 (Manhattan, New York).

I need yearly prevalence rates (percentages) for these conditions from 2015 to 2024:
- Diabetes
- Heart Disease  
- Obesity
- COPD
- Depression
- Hypertension

Return ONLY a JSON object in this exact format (no other text):
{
    "zip_code": "10001",
    "county": "New York",
    "state": "New York",
    "population": 27000,
    "yearly_data": {
        "2015": {"diabetes": 8.5, "heart_disease": 4.5, "obesity": 22.0, "copd": 4.0, "depression": 15.0, "hypertension": 25.0},
        "2016": {"diabetes": 8.7, "heart_disease": 4.6, "obesity": 22.5, "copd": 4.1, "depression": 15.5, "hypertension": 25.5},
        "2017": {"diabetes": 8.9, "heart_disease": 4.7, "obesity": 23.0, "copd": 4.2, "depression": 16.0, "hypertension": 26.0},
        "2018": {"diabetes": 9.0, "heart_disease": 4.8, "obesity": 23.5, "copd": 4.3, "depression": 16.5, "hypertension": 26.5},
        "2019": {"diabetes": 9.2, "heart_disease": 4.9, "obesity": 24.0, "copd": 4.4, "depression": 17.0, "hypertension": 27.0},
        "2020": {"diabetes": 9.5, "heart_disease": 5.0, "obesity": 25.0, "copd": 4.5, "depression": 20.0, "hypertension": 27.5},
        "2021": {"diabetes": 9.7, "heart_disease": 5.1, "obesity": 25.5, "copd": 4.6, "depression": 21.0, "hypertension": 28.0},
        "2022": {"diabetes": 9.9, "heart_disease": 5.2, "obesity": 26.0, "copd": 4.7, "depression": 21.5, "hypertension": 28.5},
        "2023": {"diabetes": 10.1, "heart_disease": 5.3, "obesity": 26.5, "copd": 4.8, "depression": 22.0, "hypertension": 29.0},
        "2024": {"diabetes": 10.3, "heart_disease": 5.4, "obesity": 27.0, "copd": 4.9, "depression": 22.5, "hypertension": 29.5}
    },
    "sources": ["CDC PLACES", "County Health Rankings"]
}

Use real data from CDC PLACES and County Health Rankings where available. Fill in realistic estimates for missing years based on trends.
"""
    
    print("Calling Gemini...")
    
    response = await asyncio.to_thread(
        client.models.generate_content,
        model="gemini-2.0-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.1,
            max_output_tokens=4000
        )
    )
    
    text = response.text
    print(f"\n{'='*80}")
    print("RAW RESPONSE:")
    print('='*80)
    print(text)
    print('='*80)
    
    # Try to parse
    print("\nAttempting to parse JSON...")
    
    # Remove markdown
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0]
    elif "```" in text:
        parts = text.split("```")
        if len(parts) >= 2:
            text = parts[1]
    
    json_start = text.find('{')
    json_end = text.rfind('}') + 1
    
    if json_start >= 0 and json_end > json_start:
        json_str = text[json_start:json_end]
        print(f"\nExtracted JSON ({len(json_str)} chars):")
        print(json_str[:500] + "..." if len(json_str) > 500 else json_str)
        
        try:
            data = json.loads(json_str)
            print("\n✓ JSON parsed successfully!")
            print(f"  ZIP: {data.get('zip_code')}")
            print(f"  County: {data.get('county')}")
            print(f"  Years: {list(data.get('yearly_data', {}).keys())}")
        except json.JSONDecodeError as e:
            print(f"\n✗ JSON parse error: {e}")
    else:
        print("\n✗ Could not find JSON in response")

if __name__ == "__main__":
    asyncio.run(test())
