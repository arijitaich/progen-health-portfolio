"""
ProGen Health - Patient Data Generator
Generates 1000 realistic patient records using Gemini 3 Pro Preview
"""

import os
import json
import csv
import time
from datetime import datetime
from google import genai

# Initialize client with API key
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

# Output file
OUTPUT_FILE = "generated_patients.csv"
BATCH_SIZE = 50
TOTAL_PATIENTS = 1000
TOTAL_BATCHES = TOTAL_PATIENTS // BATCH_SIZE

# CSV Headers matching the PatientCreate schema
CSV_HEADERS = [
    "external_id",
    "first_name", 
    "last_name",
    "date_of_birth",
    "zip_code",
    "gender",
    "chronic_conditions",
    "current_medications",
    "insurance_type"
]

def generate_batch(batch_num: int) -> list:
    """Generate a batch of 50 patients using Gemini 3 Pro Preview"""
    
    prompt = f"""Generate exactly 50 realistic patient records for a medication adherence platform.
    
This is batch {batch_num + 1} of {TOTAL_BATCHES}. Make each batch diverse.

Return ONLY a valid JSON array with 50 patient objects. No markdown, no explanation, just the JSON array.

Each patient object must have these exact fields:
- external_id: string (format: "PAT" + 5-digit number starting from {batch_num * 50 + 1:05d})
- first_name: string (realistic American first names, diverse ethnicities)
- last_name: string (realistic American last names, diverse ethnicities)
- date_of_birth: string (ISO format YYYY-MM-DD, ages 45-85 years old, weighted toward 55-75)
- zip_code: string (5 digits, use real US zip codes from various states)
- gender: string (either "male" or "female")
- chronic_conditions: array of strings (1-4 conditions from: diabetes, hypertension, hyperlipidemia, heart_failure, copd, ckd, depression, obesity, atrial_fibrillation, osteoporosis)
- current_medications: array of strings (2-8 medications appropriate for conditions, use generic names like: metformin, lisinopril, atorvastatin, amlodipine, omeprazole, levothyroxine, gabapentin, sertraline, furosemide, warfarin, carvedilol, glipizide, losartan, hydrochlorothiazide, rosuvastatin, sitagliptin, empagliflozin, eliquis, jardiance, ozempic)
- insurance_type: string (one of: "Medicare Advantage", "Medicaid", "Commercial", "Medicare Part D", "Dual Eligible")

Guidelines for realistic data:
- 60% should be Medicare Advantage or Medicare Part D (older population)
- 15% Medicaid, 15% Commercial, 10% Dual Eligible
- Patients with diabetes should have metformin, glipizide, or newer agents
- Patients with hypertension should have lisinopril, losartan, or amlodipine
- Patients with hyperlipidemia should have statins
- Create realistic medication combinations
- Vary the number of conditions (sicker patients = more meds)
- Include diverse names reflecting US demographics

Return ONLY the JSON array, starting with [ and ending with ]"""

    try:
        response = client.models.generate_content(
            model="gemini-3-pro-preview",
            contents=prompt,
        )
        
        # Parse the response
        response_text = response.text.strip()
        
        # Remove markdown code blocks if present
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            response_text = "\n".join(lines[1:-1])
        
        # Parse JSON
        patients = json.loads(response_text)
        
        print(f"  ✓ Batch {batch_num + 1}: Generated {len(patients)} patients")
        return patients
        
    except json.JSONDecodeError as e:
        print(f"  ✗ Batch {batch_num + 1}: JSON parse error - {e}")
        print(f"    Response preview: {response_text[:200]}...")
        return []
    except Exception as e:
        print(f"  ✗ Batch {batch_num + 1}: Error - {e}")
        return []


def main():
    print("=" * 60)
    print("ProGen Health - Patient Data Generator")
    print(f"Generating {TOTAL_PATIENTS} patients in {TOTAL_BATCHES} batches of {BATCH_SIZE}")
    print("=" * 60)
    print()
    
    all_patients = []
    
    for batch_num in range(TOTAL_BATCHES):
        print(f"Processing batch {batch_num + 1}/{TOTAL_BATCHES}...")
        
        patients = generate_batch(batch_num)
        all_patients.extend(patients)
        
        # Rate limiting - wait between batches
        if batch_num < TOTAL_BATCHES - 1:
            print(f"  Waiting 2 seconds before next batch...")
            time.sleep(2)
    
    print()
    print("=" * 60)
    print(f"Generation complete. Total patients: {len(all_patients)}")
    print("=" * 60)
    print()
    
    # Write to CSV
    print(f"Writing to {OUTPUT_FILE}...")
    
    with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
        writer.writeheader()
        
        for patient in all_patients:
            # Convert lists to pipe-separated strings for CSV
            row = {
                "external_id": patient.get("external_id", ""),
                "first_name": patient.get("first_name", ""),
                "last_name": patient.get("last_name", ""),
                "date_of_birth": patient.get("date_of_birth", ""),
                "zip_code": patient.get("zip_code", ""),
                "gender": patient.get("gender", ""),
                "chronic_conditions": "|".join(patient.get("chronic_conditions", [])),
                "current_medications": "|".join(patient.get("current_medications", [])),
                "insurance_type": patient.get("insurance_type", "")
            }
            writer.writerow(row)
    
    print(f"✓ Successfully wrote {len(all_patients)} patients to {OUTPUT_FILE}")
    print()
    
    # Show sample
    print("Sample patient records:")
    print("-" * 40)
    for i, patient in enumerate(all_patients[:3]):
        print(f"\nPatient {i+1}:")
        print(f"  ID: {patient.get('external_id')}")
        print(f"  Name: {patient.get('first_name')} {patient.get('last_name')}")
        print(f"  DOB: {patient.get('date_of_birth')}")
        print(f"  Zip: {patient.get('zip_code')}")
        print(f"  Insurance: {patient.get('insurance_type')}")
        print(f"  Conditions: {', '.join(patient.get('chronic_conditions', []))}")
        print(f"  Medications: {', '.join(patient.get('current_medications', []))}")


if __name__ == "__main__":
    main()
