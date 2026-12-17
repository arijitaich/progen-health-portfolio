# ProGen Healthcare AI - Patient Data Enrichment API

Generate **real patient data** from ZIP code using **US Census Bureau** and other public data sources.

## Overview

This API takes a ZIP code and automatically derives comprehensive patient data by:
1. **Fetching real Census data** (demographics, income, education, housing, transportation)
2. **Calculating area-level risk factors** (poverty rate, healthcare access proxies)
3. **Generating realistic patient profiles** based on the actual area characteristics
4. **Creating complete data** ready for the Risk Stratification API

### Data Sources
✅ **US Census Bureau ACS** - American Community Survey (ACS) 5-Year Estimates (ZIP level)  
✅ **SAHIE** - Small Area Health Insurance Estimates (County level)  
✅ **SAIPE** - Small Area Income and Poverty Estimates (County level)  
✅ **CRE** - Community Resilience Estimates (County level)  
✅ **ZBP** - ZIP Code Business Patterns (Healthcare facility density)  
✅ **Derived Calculations** - Based on real area statistics  
✅ **Public Data** - No proprietary or restricted data sources

---

## Quick Start

### 1. Get Census API Key (Free!)

Visit: https://api.census.gov/data/key_signup.html

Register and get your free API key in minutes.

### 2. Setup Environment

```bash
cd enrichment_api

# Copy environment template
copy .env.example .env

# Edit .env and add your Census API key
# CENSUS_API_KEY=your_actual_key_here
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the Server

```bash
python main.py
```

The API will be available at: `http://localhost:8002`

- **Interactive Docs**: http://localhost:8002/docs
- **ReDoc**: http://localhost:8002/redoc
- **Health Check**: http://localhost:8002/health

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | API information |
| `/health` | GET | Health check |
| `/api/v1/zip-code-data` | GET | **Get raw Census data for ZIP** |
| `/api/v1/enrich-patient` | POST | **Generate patient from ZIP** |
| `/api/v1/area-statistics` | GET | Get area health statistics |

---

## Usage Examples

### 1. Get Raw Census Data for a ZIP Code

```bash
curl "http://localhost:8002/api/v1/zip-code-data?zip_code=94103"
```

**Response:**
```json
{
  "zip_code": "94103",
  "census_data": {
    "total_population": 18245,
    "median_household_income": 87500,
    "population_below_poverty": 2456,
    "bachelors_degree_or_higher_count": 8920,
    "owner_occupied_units": 2156,
    "renter_occupied_units": 7890,
    "households_no_vehicle": 3421
  },
  "derived_metrics": {
    "poverty_rate_pct": 13.46,
    "pct_owner_occupied": 21.46,
    "pct_renter_occupied": 78.54,
    "pct_bachelors_or_higher": 48.89
  },
  "timestamp": "2025-01-27T16:45:30.123456"
}
```

### 2. Generate Complete Patient Data from ZIP

```bash
curl -X POST "http://localhost:8002/api/v1/enrich-patient?zip_code=94103"
```

**With Optional Parameters:**
```bash
curl -X POST "http://localhost:8002/api/v1/enrich-patient?zip_code=94103&age=65&gender=female"
```

**Response:** (Complete patient data ready for risk stratification)
```json
{
  "patient_id": "PT-A1B2C3D4",
  "demographics": {
    "age": 65,
    "gender": "female",
    "zip_code": "94103",
    "race_ethnicity": "White",
    "primary_language": "English",
    "marital_status": "married",
    "employment_status": "retired"
  },
  "current_medications": [
    {
      "name": "Lisinopril",
      "dosage": "10mg",
      "frequency": "once daily",
      "route": "oral",
      "indication": "Hypertension"
    }
  ],
  "adherence_history": [...],
  "clinical_data": {...},
  "social_determinants": {
    "income_level": "middle",
    "education_level": "college",
    "housing_status": "stable",
    "transportation_access": true,
    "food_security": "moderate",
    "social_support": "moderate",
    "health_literacy": "adequate"
  },
  "insurance": {
    "insurance_type": "Medicare",
    "copay_amount": 18.50,
    "deductible_met": true,
    "prior_auth_required": false,
    "financial_assistance": false
  },
  "behavioral_data": {...},
  "census_data": {
    "zip_code": "94103",
    "area_statistics": {
      "area_risk_level": "low",
      "poverty_rate": 13.46,
      "median_household_income": 87500,
      "education_level": 48.89
    }
  },
  "generated_at": "2025-01-27T16:45:30.123456",
  "data_sources": ["US Census Bureau ACS", "Derived calculations"]
}
```

### 3. Get Area Health Statistics

```bash
curl "http://localhost:8002/api/v1/area-statistics?zip_code=94103"
```

---

## How It Works

### Census Data Retrieved

From US Census Bureau ACS 5-Year Estimates:

**Demographics:**
- Total population
- Race/ethnicity distribution

**Economic:**
- Median household income
- Poverty rate
- Population below poverty line

**Education:**
- Population 25+ with Bachelor's degree or higher
- Education level distribution

**Housing:**
- Owner-occupied vs renter-occupied units
- Rent burden (% paying >35% income on rent)

**Transportation:**
- Households with no vehicle
- Workers using public transportation

### Derived Patient Data

Based on the Census data, the API generates:

**1. Demographics**
- Age (provided or default range)
- Gender (provided or random)
- Primary language (based on area Hispanic population %)
- Race/ethnicity (weighted by area demographics)

**2. Social Determinants**
- Income level → from median household income
- Education → from area education statistics
- Housing status → from owner/renter ratios
- Transportation access → from no-vehicle households
- Food security → from poverty rate
- Health literacy → from education levels

**3. Clinical Risk Factors**
- Number of medications → influenced by area poverty
- Adherence patterns → correlated with socioeconomic factors
- Comorbidities → higher in high-poverty areas
- Healthcare utilization → influenced by access barriers

**4. Insurance Type**
- Medicare (age 65+)
- Medicaid (high poverty areas)
- Commercial (middle-income areas)
- Self-Pay (very high poverty)

---

## Query Parameters

### Generate Patient

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `zip_code` | string | **Yes** | 5-digit ZIP code |
| `age` | integer | No | Patient age (18-120) |
| `gender` | string | No | "male", "female", or "other" |
| `include_notes` | boolean | No | Include clinical notes (default: true) |

### Get ZIP Code Data

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `zip_code` | string | **Yes** | 5-digit ZIP code |

---

## Integration with Risk Stratification API

### Complete Workflow

```bash
# 1. Generate patient from ZIP code
curl -X POST "http://localhost:8002/api/v1/enrich-patient?zip_code=94103" > patient.json

# 2. Send to Risk Stratification API
curl -X POST "http://localhost:8000/api/v1/risk-stratification" \
  -H "Content-Type: application/json" \
  -d @patient.json

# 3. Analyze results
# Compare area risk level with predicted patient risk
```

### Automated Testing Script

```bash
#!/bin/bash
# Test multiple ZIP codes

ZIPCODES=("94103" "10001" "90210" "60601" "33101")

for ZIP in "${ZIPCODES[@]}"; do
  echo "Testing ZIP: $ZIP"
  
  # Get area stats
  AREA_STATS=$(curl -s "http://localhost:8002/api/v1/area-statistics?zip_code=$ZIP")
  AREA_RISK=$(echo $AREA_STATS | jq -r '.statistics.area_risk_level')
  POVERTY=$(echo $AREA_STATS | jq -r '.statistics.poverty_rate')
  
  echo "Area Risk: $AREA_RISK (Poverty: $POVERTY%)"
  
  # Generate patient
  PATIENT=$(curl -s -X POST "http://localhost:8002/api/v1/enrich-patient?zip_code=$ZIP")
  PATIENT_ID=$(echo $PATIENT | jq -r '.patient_id')
  
  # Risk stratification
  RESULT=$(echo $PATIENT | curl -s -X POST "http://localhost:8000/api/v1/risk-stratification" \
    -H "Content-Type: application/json" -d @-)
  
  PREDICTED_RISK=$(echo $RESULT | jq -r '.risk_level')
  RISK_SCORE=$(echo $RESULT | jq -r '.risk_score')
  
  echo "Patient: $PATIENT_ID"
  echo "Predicted Risk: $PREDICTED_RISK (Score: $RISK_SCORE)"
  echo "---"
done
```

---

## Real-World Examples

### High-Poverty Area (Bronx, NY - 10451)
```json
{
  "zip_code": "10451",
  "census_data": {
    "median_household_income": 28500,
    "poverty_rate_pct": 37.2
  },
  "derived_patient": {
    "social_determinants": {
      "income_level": "low",
      "education_level": "high_school",
      "transportation_access": false,
      "food_security": "low"
    },
    "insurance": {
      "insurance_type": "Medicaid"
    }
  }
}
```

### Affluent Area (Beverly Hills, CA - 90210)
```json
{
  "zip_code": "90210",
  "census_data": {
    "median_household_income": 125000,
    "poverty_rate_pct": 6.8
  },
  "derived_patient": {
    "social_determinants": {
      "income_level": "high",
      "education_level": "college",
      "transportation_access": true,
      "food_security": "high"
    },
    "insurance": {
      "insurance_type": "Commercial"
    }
  }
}
```

---

## Data Quality & Accuracy

### Census Data Quality
✅ **Official Government Data** - US Census Bureau  
✅ **5-Year Estimates** - More reliable than 1-year  
✅ **Comprehensive Coverage** - All US ZIP codes  
✅ **Regular Updates** - Annual releases  

### Limitations
⚠️ **ZIP Code Level** - Data is at ZCTA (ZIP Code Tabulation Area) level  
⚠️ **Estimates** - Census data represents estimates with margins of error  
⚠️ **Lag Time** - 2022 ACS data (latest stable as of 2025)  
⚠️ **Clinical Data** - Medications/diagnoses are generated, not from Census  

### What's Real vs Generated

| Data Category | Source |
|---------------|--------|
| Population demographics | **Real** (Census) |
| Income statistics | **Real** (Census) |
| Education levels | **Real** (Census) |
| Housing characteristics | **Real** (Census) |
| Transportation access | **Real** (Census) |
| Poverty rates | **Real** (Census) |
| Race/ethnicity distribution | **Real** (Census) |
| Medications | Generated (based on common conditions) |
| Diagnoses | Generated (realistic templates) |
| Adherence history | Generated (influenced by real SDOH) |
| Behavioral patterns | Generated (correlated with area risk) |

---

## Configuration

Edit `config.yaml` to customize:

```yaml
census:
  acs_year: "2022"      # Census data vintage
  acs_survey: "acs5"    # 5-year estimates

enrichment:
  risk_thresholds:
    high_poverty_rate: 20.0
    medium_poverty_rate: 15.0
    low_income_threshold: 40000
```

---

## Error Handling

### Common Errors

**Invalid ZIP Code**
```json
{
  "detail": "No data found for ZIP code 99999"
}
```

**Missing API Key**
```json
{
  "detail": "Please set environment variable CENSUS_API_KEY"
}
```

**Census API Down**
```json
{
  "detail": "Census API returned status 503"
}
```

---

## Performance

- **Census API Call**: ~500ms - 2s
- **Data Processing**: ~50ms
- **Total Response**: ~1-3 seconds
- **Concurrent Requests**: Supported (async)

---

## Use Cases

### 1. **Research Studies**
Generate realistic patient cohorts based on actual geographic areas.

### 2. **Health Equity Analysis**
Compare outcomes across different socioeconomic areas.

### 3. **Population Health**
Understand area-level risk factors for targeted interventions.

### 4. **Model Development**
Train ML models with data that reflects real-world socioeconomic patterns.

### 5. **Policy Planning**
Identify high-need areas for resource allocation.

---

## Census Data Sources

### Integrated APIs

1. **ACS 5-Year** (ZIP code level)
   - Demographics, income, poverty, education, housing, transportation
   - See: [Census ACS Documentation](https://www.census.gov/data/developers/data-sets/acs-5year.html)

2. **SAHIE** (County level) 
   - Health insurance coverage rates (insured/uninsured percentages)
   - See: `SAHIE_INTEGRATION.md` for details

3. **SAIPE** (County level)
   - Enhanced poverty and income estimates (combines ACS + administrative data)
   - More accurate than ACS for poverty metrics

4. **CRE** (County level)
   - Community vulnerability and resilience scores
   - Tracks social vulnerability components (0-3+ risk factors)

5. **ZBP** (ZIP code level) ✨ NEW
   - Healthcare facility density (pharmacies, clinics, hospitals)
   - Grocery store access (food desert proxy)
   - See: `ZBP_INTEGRATION.md` for details

### Future Enhancements

- [ ] Planning Database (PDB) for block group precision
- [ ] ACS 1-Year data for recent trends
- [ ] Historical trend analysis
- [ ] Environmental health factors (EPA data)
- [ ] Healthcare outcomes data integration

---

## Privacy & Compliance

✅ **No PHI/PII** - Uses only aggregated Census data  
✅ **Public Data Only** - All sources are publicly available  
✅ **HIPAA Safe** - Generated data, not real patients  
✅ **Research Compliant** - Suitable for IRB-approved studies  

---

## Support & Resources

**Census API Documentation**: https://www.census.gov/data/developers/data-sets.html  
**Get API Key**: https://api.census.gov/data/key_signup.html  
**API Docs**: http://localhost:8002/docs

---

## License

Copyright © 2025 ProGen Healthcare AI. All rights reserved.

---

**Built with ❤️ for ProGen Healthcare AI**

*Real data. Real insights. Better healthcare.*
