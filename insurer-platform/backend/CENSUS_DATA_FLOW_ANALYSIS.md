# Census Data Fetching Flow: From ZIP Code to Comprehensive Data

## Overview
This document traces how the system fetches census data from **multiple federal data sources** using just a **ZIP code** as the starting point. The enrichment API orchestrates calls to 5 different Census Bureau APIs plus external geocoding services.

---

## Data Flow Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          USER INPUT: ZIP CODE                            │
│                            (e.g., "94103")                               │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ↓
┌─────────────────────────────────────────────────────────────────────────┐
│                    STEP 1: GEOCODING & FIPS LOOKUP                      │
│                                                                           │
│  ┌─────────────────────────────┐      ┌──────────────────────────────┐  │
│  │  Zippopotam API             │      │  FCC Geo API                 │  │
│  │  api.zippopotam.us          │  →   │  geo.fcc.gov                 │  │
│  │                             │      │                              │  │
│  │  Returns: Lat/Lon           │      │  Returns: State + County     │  │
│  │  - latitude: 37.7749        │      │  - state_fips: "06"          │  │
│  │  - longitude: -122.4194     │      │  - county_fips: "075"        │  │
│  └─────────────────────────────┘      │  - county_name: "San Fran"   │  │
│                                        └──────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ↓
┌─────────────────────────────────────────────────────────────────────────┐
│              STEP 2: PARALLEL CENSUS DATA FETCHING                      │
│                     (5 Different Census APIs)                           │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┼───────────────┐
                    │               │               │
                    ↓               ↓               ↓
┌───────────────────────┐  ┌───────────────────┐  ┌──────────────────────┐
│   1. ACS DATA         │  │  2. SAHIE DATA    │  │  3. SAIPE DATA       │
│   (Demographics)      │  │  (Insurance)      │  │  (Poverty/Income)    │
│                       │  │                   │  │                      │
│ Source: ACS 5-Year    │  │ Source: SAHIE     │  │ Source: SAIPE        │
│ API Endpoint:         │  │ API Endpoint:     │  │ API Endpoint:        │
│ /data/2022/acs/acs5   │  │ /timeseries/      │  │ /timeseries/         │
│                       │  │  healthins/sahie  │  │  poverty/saipe       │
│ Geography: ZIP Code   │  │ Geography: County │  │ Geography: County    │
│ Tabulation Area       │  │                   │  │                      │
└───────────────────────┘  └───────────────────┘  └──────────────────────┘
         │                          │                        │
         ↓                          ↓                        ↓
┌───────────────────────┐  ┌───────────────────┐  ┌──────────────────────┐
│   4. CRE DATA         │  │  5. ZBP DATA      │  │                      │
│   (Resilience)        │  │  (Business)       │  │                      │
│                       │  │                   │  │                      │
│ Source: CRE 2023      │  │ Source: ZBP 2023  │  │                      │
│ API Endpoint:         │  │ API Endpoint:     │  │                      │
│ /data/2023/cre        │  │ /data/2023/cbp    │  │                      │
│                       │  │                   │  │                      │
│ Geography: County     │  │ Geography: ZIP    │  │                      │
└───────────────────────┘  └───────────────────┘  └──────────────────────┘
                    │
                    └───────────────┬───────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────────┐
│                   STEP 3: DATA AGGREGATION & ENRICHMENT                 │
│                                                                           │
│  - Combine all data sources                                              │
│  - Calculate derived metrics                                             │
│  - Generate risk scores                                                  │
│  - Map to SDOH categories                                                │
└─────────────────────────────────────────────────────────────────────────┘
                                    ↓
┌─────────────────────────────────────────────────────────────────────────┐
│                        FINAL OUTPUT: ENRICHED DATA                       │
│                                                                           │
│  {                                                                        │
│    "census_data": {...},                                                 │
│    "social_determinants": {...},                                         │
│    "insurance_analytics": {...},                                         │
│    "live_intelligence": {...}                                            │
│  }                                                                        │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## STEP 1: Geocoding & FIPS Code Resolution

### Why This Step?
**ZIP codes alone cannot query most Census APIs.** Census Bureau organizes data by:
- **State FIPS** (2-digit state code)
- **County FIPS** (3-digit county code within state)
- **ZIP Code Tabulation Area (ZCTA)** for some datasets

We must first convert ZIP → County FIPS to access most Census datasets.

### Process Flow

#### 1.1 Get Coordinates from Zippopotam
**Code Location:** `services/data_enrichment.py` lines 116-138

```python
async def get_county_from_zip(self, zip_code: str) -> Dict[str, str]:
    # Step 1: Get coordinates from Zippopotam API
    async with httpx.AsyncClient(timeout=600) as client:
        zippo_resp = await client.get(f"https://api.zippopotam.us/us/{zip_code}")
    
    zippo_data = zippo_resp.json()
    places = zippo_data.get("places", [])
    place = places[0]
    
    latitude = place.get("latitude", "")   # e.g., "37.7749"
    longitude = place.get("longitude", "") # e.g., "-122.4194"
```

**Zippopotam API:**
- **URL:** `https://api.zippopotam.us/us/{zip_code}`
- **Method:** GET
- **Free:** Yes, no API key required
- **Response:**
```json
{
  "post code": "94103",
  "country": "United States",
  "country abbreviation": "US",
  "places": [
    {
      "place name": "San Francisco",
      "longitude": "-122.4194",
      "latitude": "37.7749",
      "state": "California",
      "state abbreviation": "CA"
    }
  ]
}
```

#### 1.2 Convert Coordinates to FIPS Codes
**Code Location:** `services/data_enrichment.py` lines 140-179

```python
# Step 2: Use FCC API to get county FIPS from coordinates
fcc_url = "https://geo.fcc.gov/api/census/area"
params = {
    "lat": latitude,
    "lon": longitude,
    "format": "json"
}

async with httpx.AsyncClient(timeout=600, follow_redirects=True) as client:
    resp = await client.get(fcc_url, params=params)

data = resp.json()
results = data.get("results", [])
result = results[0]

county_fips_full = result.get("county_fips", "")  # Format: "SSCCC" (state+county)

# Split into state (first 2 digits) and county (last 3 digits)
state_fips = county_fips_full[:2]      # "06" = California
county_fips = county_fips_full[2:]     # "075" = San Francisco County
county_name = result.get("county_name", "")  # "San Francisco"
```

**FCC Geo API:**
- **URL:** `https://geo.fcc.gov/api/census/area`
- **Method:** GET
- **Free:** Yes, no API key required
- **Purpose:** Most reliable way to get FIPS codes from coordinates
- **Response:**
```json
{
  "results": [
    {
      "county_fips": "06075",
      "county_name": "San Francisco",
      "state_code": "CA",
      "state_fips": "06",
      "block_fips": "060750101001000"
    }
  ]
}
```

**Why FCC instead of Census Geocoder?**
- FCC API is more reliable and faster
- Census geocoder has intermittent availability issues
- FCC provides same FIPS codes as Census Bureau

---

## STEP 2: Fetching Data from Multiple Census APIs

### 2.1 ACS - American Community Survey
**Code Location:** `services/data_enrichment.py` lines 471-556

#### What is ACS?
- **Full Name:** American Community Survey 5-Year Estimates
- **Agency:** US Census Bureau
- **Frequency:** Annual (rolling 5-year averages)
- **Coverage:** All ZIP codes with residential population
- **Purpose:** Most comprehensive demographic/socioeconomic data

#### API Request
```python
async def get_census_data(self, zip_code: str) -> Dict[str, Any]:
    # Build variable list
    var_list = ",".join(["NAME"] + list(self.census_variables.keys()))
    
    # Try ACS 1-Year first (more recent, but only for pop >= 65k)
    base_url = f"https://api.census.gov/data/{self.acs_year_1year}/acs/acs1"
    url = f"{base_url}?get={var_list}&for=zip code tabulation area:{zip_code}&key={self.census_api_key}"
    
    # If 1-Year fails, fall back to 5-Year (more reliable)
    base_url = f"https://api.census.gov/data/{self.acs_year}/acs/{self.acs_survey}"
    url = f"{base_url}?get={var_list}&for=zip code tabulation area:{zip_code}&key={self.census_api_key}"
```

**API Details:**
- **URL:** `https://api.census.gov/data/2022/acs/acs5`
- **Authentication:** Requires free Census API key
- **Geography:** ZIP Code Tabulation Area (ZCTA)
- **Variables Fetched:** 13+ variables in a single request

#### Variables Requested
**Code Location:** `services/data_enrichment.py` lines 94-112

```python
self.census_variables = {
    # Population
    "B01003_001E": "total_population",
    
    # Income / Poverty
    "B19013_001E": "median_household_income",
    "B17001_001E": "population_for_poverty_status",
    "B17001_002E": "population_below_poverty",
    
    # Education (population 25+)
    "B15003_001E": "population_25_plus_for_education",
    "B15003_022E": "bachelors_degree_or_higher_count",
    
    # Housing
    "B25003_002E": "owner_occupied_units",
    "B25003_003E": "renter_occupied_units",
    "B25070_001E": "renter_households_total",
    "B25070_008E": "renter_households_rent_over_35pct",
    
    # Vehicle / Transport
    "B08201_002E": "households_no_vehicle",
    "B08301_010E": "workers_commute_public_transport",
    
    # Race / Ethnicity
    "B02001_002E": "white_alone_count",
    "B02001_003E": "black_alone_count",
    "B03001_003E": "hispanic_latino_origin_count"
}
```

**ACS Table Prefixes:**
- **B-tables** (Base tables) - Used for precise counts
- **DP-tables** (Data Profile) - Pre-calculated percentages
- **S-tables** (Subject tables) - Thematic summaries

**Why B-tables?**
- All from same endpoint (single API call)
- More granular control over calculations
- Consistent data structure

#### Sample Response
```json
[
  ["NAME", "B01003_001E", "B19013_001E", "B17001_001E", "B17001_002E", ...],
  ["ZCTA5 94103", "18245", "87500", "17890", "2456", ...]
]
```

**Response Format:**
- First row: Variable codes
- Second row: Values
- Values can be numbers or sentinel values:
  - `-666666666` = Data not available
  - `-999999999` = Suppressed for confidentiality
  - `-888888888` = Median in extreme interval
  - `-222222222` = Too few sample cases

#### Data Processing
**Code Location:** `services/data_enrichment.py` lines 537-556

```python
# Convert to friendly names and numbers
CENSUS_SENTINEL_VALUES = {-666666666, -999999999, -888888888, -222222222}

result = {}
for var_code, friendly in self.census_variables.items():
    val = raw.get(var_code)
    if val is None or val == "":
        result[friendly] = None
    else:
        try:
            num_val = int(val)
            # Check for Census Bureau sentinel values
            if num_val in CENSUS_SENTINEL_VALUES:
                result[friendly] = None
            else:
                result[friendly] = num_val
        except ValueError:
            result[friendly] = val
```

**Output Structure:**
```python
{
    "total_population": 18245,
    "median_household_income": 87500,
    "population_for_poverty_status": 17890,
    "population_below_poverty": 2456,
    "bachelors_degree_or_higher_count": 8920,
    "owner_occupied_units": 2156,
    "renter_occupied_units": 7890,
    "households_no_vehicle": 3421,
    "_data_source": "ACS acs5 2022"
}
```

---

### 2.2 SAHIE - Small Area Health Insurance Estimates
**Code Location:** `services/data_enrichment.py` lines 181-234

#### What is SAHIE?
- **Full Name:** Small Area Health Insurance Estimates
- **Agency:** US Census Bureau
- **Frequency:** Annual
- **Geography:** County-level
- **Purpose:** Health insurance coverage rates by demographic groups

#### API Request
```python
async def get_sahie_data(self, state_fips: str, county_fips: str) -> Dict[str, Any]:
    sahie_year = "2022"  # Latest available year
    sahie_url = "https://api.census.gov/data/timeseries/healthins/sahie"
    
    # Get overall uninsured rate (all ages, both sexes, all incomes)
    params = {
        "get": "NAME,NIC_PT,NUI_PT,PCTIC_PT,PCTUI_PT",
        "for": f"county:{county_fips}",
        "in": f"state:{state_fips}",
        "time": sahie_year,
        "AGECAT": "0",  # All ages
        "SEXCAT": "0",  # Both sexes
        "IPRCAT": "0",  # All income levels
        "key": self.census_api_key
    }
```

**API Details:**
- **URL:** `https://api.census.gov/data/timeseries/healthins/sahie`
- **Authentication:** Requires Census API key
- **Geography:** County (uses FIPS from Step 1)
- **Time Series:** Annual data from 2006-2022

#### Variables
- **NIC_PT** - Number Insured, estimate, percent
- **NUI_PT** - Number Uninsured, estimate, percent
- **PCTIC_PT** - Percent Insured
- **PCTUI_PT** - Percent Uninsured

#### Demographic Filters
- **AGECAT:** 0=All, 1=0-18, 2=19-64, 3=65+, 4=40-64, 5=50-64
- **SEXCAT:** 0=Both, 1=Male, 2=Female
- **IPRCAT:** 0=All, 1=<138% FPL, 2=138-400% FPL, 3=>400% FPL

#### Sample Response
```json
[
  ["NAME", "NIC_PT", "NUI_PT", "PCTIC_PT", "PCTUI_PT", "state", "county", "time"],
  ["San Francisco County, CA", "85234", "9876", "89.6", "10.4", "06", "075", "2022"]
]
```

**Output Structure:**
```python
{
    "county_name": "San Francisco County, CA",
    "insured_count": 85234.0,
    "uninsured_count": 9876.0,
    "insured_percentage": 89.6,
    "uninsured_percentage": 10.4,
    "year": "2022"
}
```

---

### 2.3 SAIPE - Small Area Income and Poverty Estimates
**Code Location:** `services/data_enrichment.py` lines 236-291

#### What is SAIPE?
- **Full Name:** Small Area Income and Poverty Estimates
- **Agency:** US Census Bureau
- **Frequency:** Annual
- **Geography:** County-level
- **Purpose:** More accurate poverty and income estimates than ACS

#### Why SAIPE in Addition to ACS?
- **SAIPE uses modeling:** Combines ACS, tax records, program data
- **More accurate:** Especially for small counties
- **County-level focus:** Better for area-level risk assessment
- **Updated annually:** More timely than 5-year ACS averages

#### API Request
```python
async def get_saipe_data(self, state_fips: str, county_fips: str) -> Dict[str, Any]:
    saipe_year = "2022"
    saipe_url = "https://api.census.gov/data/timeseries/poverty/saipe"
    
    params = {
        "get": "NAME,SAEPOVALL_PT,SAEPOVRTALL_PT,SAEPOV0_17_PT,SAEPOV5_17R_PT,SAEMHI_PT,SAEPOVU_ALL",
        "for": f"county:{county_fips}",
        "in": f"state:{state_fips}",
        "YEAR": saipe_year,
        "key": self.census_api_key
    }
```

**API Details:**
- **URL:** `https://api.census.gov/data/timeseries/poverty/saipe`
- **Authentication:** Requires Census API key
- **Geography:** County
- **Time Series:** Annual data from 1989-2022

#### Variables
- **SAEPOVALL_PT** - Total people in poverty (count)
- **SAEPOVRTALL_PT** - Poverty rate all ages (percentage)
- **SAEPOV0_17_PT** - Children under 18 in poverty (count)
- **SAEPOV5_17R_PT** - Children 5-17 in poverty (count)
- **SAEMHI_PT** - Median household income (dollars)
- **SAEPOVU_ALL** - Poverty universe population

#### Sample Response
```json
[
  ["NAME", "SAEPOVALL_PT", "SAEPOVRTALL_PT", "SAEPOV0_17_PT", "SAEMHI_PT", ...],
  ["San Francisco County, CA", "95000", "10.5", "15000", "119000", ...]
]
```

**Output Structure:**
```python
{
    "county_name": "San Francisco County, CA",
    "total_poverty_count": 95000,
    "poverty_rate_pct": 10.5,
    "children_under_18_poverty_count": 15000,
    "children_5_17_poverty_count": 12000,
    "median_household_income": 119000,
    "poverty_universe_count": 900000,
    "year": "2022"
}
```

---

### 2.4 CRE - Community Resilience Estimates
**Code Location:** `services/data_enrichment.py` lines 293-356

#### What is CRE?
- **Full Name:** Community Resilience Estimates
- **Agency:** US Census Bureau
- **Frequency:** Annual
- **Geography:** County and Tract
- **Purpose:** Social vulnerability assessment based on multiple risk components

#### Risk Components Measured
CRE evaluates **8 risk components:**
1. **Crowding:** >1 person per room
2. **No Vehicle:** Household has no vehicle
3. **Group Quarters:** Living in institutional settings
4. **No High School Diploma**
5. **Single Parent Household**
6. **English Language Proficiency**
7. **Poverty:** Income below poverty line
8. **Disability**

**Vulnerability Categories:**
- **0 components:** Most resilient (low risk)
- **1-2 components:** Moderate vulnerability
- **3+ components:** Least resilient (high risk)

#### API Request
```python
async def get_cre_data(self, state_fips: str, county_fips: str, tract: Optional[str] = None) -> Dict[str, Any]:
    cre_year = "2023"
    cre_url = "https://api.census.gov/data/2023/cre"
    
    params = {
        "get": "NAME,POPUNI,PRED0_E,PRED0_PE,PRED12_E,PRED12_PE,PRED3_E,PRED3_PE",
        "for": f"county:{county_fips}",
        "in": f"state:{state_fips}",
        "key": self.census_api_key
    }
```

**API Details:**
- **URL:** `https://api.census.gov/data/2023/cre`
- **Authentication:** Requires Census API key
- **Geography:** County (can also query tract-level)
- **Latest Year:** 2023

#### Variables
- **POPUNI** - Population universe
- **PRED0_E** - Population with 0 components (estimate)
- **PRED0_PE** - Population with 0 components (percentage)
- **PRED12_E** - Population with 1-2 components (estimate)
- **PRED12_PE** - Population with 1-2 components (percentage)
- **PRED3_E** - Population with 3+ components (estimate)
- **PRED3_PE** - Population with 3+ components (percentage)

#### Vulnerability Score Calculation
**Code Location:** `services/data_enrichment.py` lines 320-334

```python
# Calculate overall vulnerability score (weighted by population percentages)
pred0_pct = float(raw.get("PRED0_PE", 0))   # 0 components (low risk)
pred12_pct = float(raw.get("PRED12_PE", 0)) # 1-2 components (medium risk)
pred3_pct = float(raw.get("PRED3_PE", 0))   # 3+ components (high risk)

# Weighted vulnerability score (0-1 scale, higher = more vulnerable)
vulnerability_score = (pred0_pct * 0.0 + pred12_pct * 0.5 + pred3_pct * 1.0) / 100.0

# Determine risk level
if vulnerability_score < 0.3:
    risk_level = "low"
elif vulnerability_score < 0.6:
    risk_level = "moderate"
else:
    risk_level = "high"
```

**Example Calculation:**
- 30% have 0 components → 30% × 0.0 = 0
- 50% have 1-2 components → 50% × 0.5 = 25
- 20% have 3+ components → 20% × 1.0 = 20
- **Total:** (0 + 25 + 20) / 100 = **0.45 = "moderate" risk**

#### Sample Response
```json
[
  ["NAME", "POPUNI", "PRED0_E", "PRED0_PE", "PRED12_E", "PRED12_PE", "PRED3_E", "PRED3_PE", ...],
  ["San Francisco County, CA", "873965", "262189", "30.0", "436983", "50.0", "174793", "20.0", ...]
]
```

**Output Structure:**
```python
{
    "county_name": "San Francisco County, CA",
    "population": 873965,
    "zero_components_count": 262189,
    "zero_components_pct": 30.0,
    "one_two_components_count": 436983,
    "one_two_components_pct": 50.0,
    "three_plus_components_count": 174793,
    "three_plus_components_pct": 20.0,
    "vulnerability_score": 0.450,
    "risk_level": "moderate",
    "year": "2023"
}
```

---

### 2.5 ZBP - ZIP Code Business Patterns
**Code Location:** `services/data_enrichment.py` lines 358-469

#### What is ZBP?
- **Full Name:** ZIP Code Business Patterns
- **Agency:** US Census Bureau (from County Business Patterns)
- **Frequency:** Annual
- **Geography:** ZIP Code
- **Purpose:** Business establishment counts by industry (NAICS codes)

#### Why ZBP for Healthcare Access?
- **Direct measure:** Counts actual facilities in ZIP code
- **Healthcare-specific:** Pharmacies, clinics, hospitals
- **Food access:** Grocery stores as food desert indicator
- **More accurate than distance:** Actual establishments vs. proximity

#### NAICS Codes Queried
**Code Location:** `services/data_enrichment.py` lines 374-381

```python
naics_codes = {
    "621": "ambulatory_health_services",  # Clinics, doctors offices
    "622": "hospitals",                    # Hospitals
    "446110": "pharmacies",                # Pharmacies and drug stores
    "4451": "grocery_stores"               # Grocery stores (food access)
}
```

**NAICS Code Hierarchy:**
- **621** - Ambulatory Health Care Services (outpatient care)
  - 6211 - Offices of Physicians
  - 6212 - Offices of Dentists
  - 6213 - Offices of Other Health Practitioners
- **622** - Hospitals
  - 6221 - General Medical and Surgical Hospitals
  - 6222 - Psychiatric and Substance Abuse Hospitals
- **446110** - Pharmacies and Drug Stores (6-digit = most specific)
- **4451** - Grocery Stores (4-digit = broader category)

#### API Request (One per NAICS Code)
```python
async def get_zbp_data(self, zip_code: str) -> Dict[str, Any]:
    zbp_year = "2023"
    zbp_url = f"https://api.census.gov/data/{zbp_year}/cbp"
    
    for naics_code, facility_type in naics_codes.items():
        params = {
            "get": "NAME,ESTAB,EMP,NAICS2017_LABEL",
            "for": f"zipcode:{zip_code}",
            "NAICS2017": naics_code,
            "key": self.census_api_key
        }
        
        resp = await client.get(zbp_url, params=params)
```

**API Details:**
- **URL:** `https://api.census.gov/data/2023/cbp`
- **Authentication:** Requires Census API key
- **Geography:** ZIP Code (not ZCTA!)
- **Multiple Calls:** One per NAICS code (4 calls total)

#### Variables
- **ESTAB** - Number of establishments
- **EMP** - Number of employees
- **NAICS2017_LABEL** - Industry description

#### Access Level Calculation
**Code Location:** `services/data_enrichment.py` lines 420-450

```python
# Calculate totals
total_healthcare = sum(
    f.get("establishments", 0) 
    for k, f in healthcare_facilities.items() 
    if k in ["ambulatory_health_services", "hospitals"]
)
total_pharmacies = healthcare_facilities.get("pharmacies", {}).get("establishments", 0)
total_grocery = healthcare_facilities.get("grocery_stores", {}).get("establishments", 0)

# Determine access levels
if total_healthcare >= 5:
    healthcare_access = "high"
elif total_healthcare >= 2:
    healthcare_access = "moderate"
else:
    healthcare_access = "limited"

if total_pharmacies >= 3:
    pharmacy_access = "high"
elif total_pharmacies >= 1:
    pharmacy_access = "moderate"
else:
    pharmacy_access = "limited"  # CRITICAL for adherence

if total_grocery >= 2:
    food_access = "adequate"
elif total_grocery >= 1:
    food_access = "limited"
else:
    food_access = "food_desert"  # Indicates food insecurity
```

**Access Thresholds:**
- **Healthcare:** 5+ = high, 2-4 = moderate, 0-1 = limited
- **Pharmacy:** 3+ = high, 1-2 = moderate, 0 = limited
- **Food:** 2+ = adequate, 1 = limited, 0 = food desert

#### Sample Responses (4 separate API calls)

**Call 1: Ambulatory Health (NAICS 621)**
```json
[
  ["NAME", "ESTAB", "EMP", "NAICS2017_LABEL", "NAICS2017", "zipcode"],
  ["94103", "12", "245", "Ambulatory health care services", "621", "94103"]
]
```

**Call 2: Hospitals (NAICS 622)**
```json
[
  ["NAME", "ESTAB", "EMP", "NAICS2017_LABEL", "NAICS2017", "zipcode"],
  ["94103", "1", "1200", "Hospitals", "622", "94103"]
]
```

**Call 3: Pharmacies (NAICS 446110)**
```json
[
  ["NAME", "ESTAB", "EMP", "NAICS2017_LABEL", "NAICS2017", "zipcode"],
  ["94103", "5", "42", "Pharmacies and drug stores", "446110", "94103"]
]
```

**Call 4: Grocery Stores (NAICS 4451)**
```json
[
  ["NAME", "ESTAB", "EMP", "NAICS2017_LABEL", "NAICS2017", "zipcode"],
  ["94103", "3", "78", "Grocery stores", "4451", "94103"]
]
```

#### Output Structure
```python
{
    "zip_code": "94103",
    "facilities": {
        "ambulatory_health_services": {
            "establishments": 12,
            "employees": 245,
            "naics_code": "621",
            "description": "Ambulatory health care services"
        },
        "hospitals": {
            "establishments": 1,
            "employees": 1200,
            "naics_code": "622",
            "description": "Hospitals"
        },
        "pharmacies": {
            "establishments": 5,
            "employees": 42,
            "naics_code": "446110",
            "description": "Pharmacies and drug stores"
        },
        "grocery_stores": {
            "establishments": 3,
            "employees": 78,
            "naics_code": "4451",
            "description": "Grocery stores"
        }
    },
    "totals": {
        "healthcare_facilities": 13,  # ambulatory + hospitals
        "pharmacies": 5,
        "grocery_stores": 3
    },
    "access_levels": {
        "healthcare_facility_access": "high",
        "pharmacy_access": "high",
        "food_access": "adequate"
    },
    "year": "2023"
}
```

---

## STEP 3: Data Aggregation & Risk Calculation

### 3.1 Derived Metrics Calculation
**Code Location:** `services/data_enrichment.py` lines 558-589

After fetching raw Census data, the system calculates derived metrics:

```python
def calculate_derived_metrics(self, census_data: Dict[str, Any]) -> Dict[str, Any]:
    metrics = {}
    
    # 1. Poverty rate
    pop_for_pov = census_data.get("population_for_poverty_status") or 0
    below_pov = census_data.get("population_below_poverty") or 0
    if pop_for_pov > 0:
        metrics["poverty_rate_pct"] = round(100 * below_pov / pop_for_pov, 2)
    
    # 2. Owner vs renter percentages
    own = census_data.get("owner_occupied_units", 0) or 0
    rent = census_data.get("renter_occupied_units", 0) or 0
    total_hh = own + rent
    if total_hh > 0:
        metrics["pct_owner_occupied"] = round(100 * own / total_hh, 2)
        metrics["pct_renter_occupied"] = round(100 * rent / total_hh, 2)
    
    # 3. Rent burden (paying >35% of income on rent)
    rent_tot = census_data.get("renter_households_total")
    rent_burdened = census_data.get("renter_households_rent_over_35pct")
    if rent_tot and rent_burdened:
        metrics["pct_rent_burdened_renters"] = round(100 * rent_burdened / rent_tot, 2)
    
    # 4. Education level
    pop_25_plus = census_data.get("population_25_plus_for_education")
    bachelors_plus = census_data.get("bachelors_degree_or_higher_count")
    if pop_25_plus and bachelors_plus:
        metrics["pct_bachelors_or_higher"] = round(100 * bachelors_plus / pop_25_plus, 2)
    
    return metrics
```

**Example Output:**
```python
{
    "poverty_rate_pct": 13.73,
    "pct_owner_occupied": 21.46,
    "pct_renter_occupied": 78.54,
    "pct_rent_burdened_renters": 45.2,
    "pct_bachelors_or_higher": 65.8
}
```

### 3.2 Area Health Statistics
**Code Location:** `services/data_enrichment.py` lines 591-750

Combines all data sources to calculate area-level adherence risk:

```python
def get_area_health_statistics(
    self, 
    census_data: Dict[str, Any],
    zbp_data: Optional[Dict[str, Any]] = None,
    sahie_data: Optional[Dict[str, Any]] = None,
    saipe_data: Optional[Dict[str, Any]] = None,
    cre_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    
    # Start with base risk score
    area_risk_score = 0.0
    risk_factors = []
    
    # Factor 1: Poverty (from SAIPE if available, else ACS)
    if saipe_data and saipe_data.get("poverty_rate_pct"):
        poverty_rate = saipe_data["poverty_rate_pct"]
    else:
        metrics = self.calculate_derived_metrics(census_data)
        poverty_rate = metrics.get("poverty_rate_pct", 0)
    
    if poverty_rate > 20:
        area_risk_score += 0.15
        risk_factors.append(f"High poverty rate ({poverty_rate:.1f}%)")
    elif poverty_rate > 10:
        area_risk_score += 0.08
    
    # Factor 2: Uninsured rate (from SAHIE)
    if sahie_data:
        uninsured_pct = sahie_data.get("uninsured_percentage", 0)
        if uninsured_pct > 15:
            area_risk_score += 0.12
            risk_factors.append(f"High uninsured rate ({uninsured_pct:.1f}%)")
    
    # Factor 3: Healthcare access (from ZBP)
    if zbp_data:
        access_levels = zbp_data.get("access_levels", {})
        
        pharmacy_access = access_levels.get("pharmacy_access")
        if pharmacy_access == "limited":
            area_risk_score += 0.15
            risk_factors.append("Limited pharmacy access")
        
        healthcare_access = access_levels.get("healthcare_facility_access")
        if healthcare_access == "limited":
            area_risk_score += 0.10
        
        food_access = access_levels.get("food_access")
        if food_access == "food_desert":
            area_risk_score += 0.10
            risk_factors.append("Food desert")
    
    # Factor 4: Community vulnerability (from CRE)
    if cre_data:
        vuln_score = cre_data.get("vulnerability_score", 0)
        if vuln_score >= 0.6:
            area_risk_score += 0.12
            risk_factors.append("High community vulnerability")
    
    # Factor 5: Transportation barriers
    no_vehicle_pct = metrics.get("pct_no_vehicle", 0)
    if no_vehicle_pct > 15:
        area_risk_score += 0.08
        risk_factors.append("High percentage without vehicle access")
    
    # Classify risk level
    if area_risk_score >= 0.5:
        adherence_risk_level = "critical"
    elif area_risk_score >= 0.35:
        adherence_risk_level = "high"
    elif area_risk_score >= 0.20:
        adherence_risk_level = "elevated"
    else:
        adherence_risk_level = "low"
    
    return {
        "adherence_risk_score": round(area_risk_score, 3),
        "adherence_risk_level": adherence_risk_level,
        "risk_factors": risk_factors,
        "uninsured_rate": uninsured_pct if sahie_data else None,
        "poverty_rate": poverty_rate,
        # ... additional statistics
    }
```

---

## Complete Data Sources Summary

| Data Source | API URL | Geography | Key Variables | Purpose |
|------------|---------|-----------|---------------|---------|
| **Zippopotam** | api.zippopotam.us | ZIP | Lat/Lon | Geocoding |
| **FCC Geo** | geo.fcc.gov | Coordinates | State/County FIPS | FIPS resolution |
| **ACS 5-Year** | /data/2022/acs/acs5 | ZCTA | 13+ demographic vars | Core demographics |
| **SAHIE** | /timeseries/healthins/sahie | County | Insurance coverage | Uninsured rates |
| **SAIPE** | /timeseries/poverty/saipe | County | Poverty/income | Accurate poverty |
| **CRE** | /data/2023/cre | County | Vulnerability components | Social vulnerability |
| **ZBP** | /data/2023/cbp | ZIP | Business establishments | Healthcare access |

### API Call Sequence
```
1. Zippopotam (ZIP → Coordinates)       [1 call]
2. FCC (Coordinates → FIPS)              [1 call]
3. ACS (ZCTA → Demographics)             [1 call - tries 1-year, then 5-year]
4. SAHIE (County → Insurance)            [1 call]
5. SAIPE (County → Poverty)              [1 call]
6. CRE (County → Vulnerability)          [1 call]
7. ZBP (ZIP → Facilities)                [4 calls - one per NAICS code]

TOTAL: 10 API calls for complete enrichment
```

---

## Authentication Requirements

### Census API Key
**Required for:** ACS, SAHIE, SAIPE, CRE, ZBP  
**How to get:** https://api.census.gov/data/key_signup.html  
**Free:** Yes  
**Limits:** 500 calls/day per IP (can request increase)

**Setup:**
```bash
# .env file
CENSUS_API_KEY=your_key_here
```

**No API Key Required:** Zippopotam, FCC Geo

---

## Error Handling & Fallbacks

### 1. ZIP Code Not Found
```python
if resp.status_code == 404:
    raise Exception(
        f"ZIP code {zip_code} not found in Census data. "
        "This may be a PO Box only ZIP, military base, or area "
        "without residential population."
    )
```

### 2. Missing Data Graceful Degradation
```python
# Each dataset is optional
sahie_data = await get_sahie_data(state_fips, county_fips)  # Returns None if fails
saipe_data = await get_saipe_data(state_fips, county_fips)  # Returns None if fails
cre_data = await get_cre_data(state_fips, county_fips)      # Returns None if fails
zbp_data = await get_zbp_data(zip_code)                     # Returns None if fails

# Risk calculation continues with available data
```

### 3. Sentinel Value Handling
```python
CENSUS_SENTINEL_VALUES = {-666666666, -999999999, -888888888, -222222222}

if num_val in CENSUS_SENTINEL_VALUES:
    result[friendly] = None  # Treat as missing, don't use for calculations
```

---

## Performance & Caching

### Response Times (Typical)
- **Zippopotam:** 100-300ms
- **FCC Geo:** 200-500ms
- **ACS:** 500-2000ms
- **SAHIE:** 400-1500ms
- **SAIPE:** 400-1500ms
- **CRE:** 400-1500ms
- **ZBP (4 calls):** 1600-6000ms

**Total:** 3-12 seconds for complete enrichment

### Caching Strategy
**Code Location:** `services/census_service.py` decorator `@cached(ttl_seconds=...)`

```python
@cached(ttl_seconds=86400)  # 24 hours
async def get_location_from_zip(zip_code: str):
    # FIPS codes rarely change

@cached(ttl_seconds=3600)   # 1 hour
async def get_acs_data(...):
    # Demographics stable within day

@cached(ttl_seconds=3600)   # 1 hour
async def get_zbp_data(zip_code: str):
    # Business counts don't change rapidly
```

---

## Data Quality & Limitations

### 1. ZIP Code vs ZCTA Mismatch
- **ZIP codes** = USPS delivery routes (change frequently)
- **ZCTAs** = Census statistical areas (updated every 10 years)
- **Impact:** Some ZIP codes may not have exact ZCTA match

### 2. County-Level Data for ZIP
- SAHIE, SAIPE, CRE are **county-level only**
- Applied to entire ZIP even though ZIP may span counties
- **Mitigation:** Use ZIP-level ZBP for more granular facility data

### 3. Data Freshness
- **ACS 5-Year:** 5-year rolling average (lag: 1-2 years)
- **SAHIE/SAIPE:** Annual (lag: 1-2 years)
- **CRE:** Annual (lag: 1 year)
- **ZBP:** Annual (lag: 1-2 years)

### 4. Suppressed Data
Census suppresses data for:
- Small populations (confidentiality)
- Statistical reliability issues
- **Solution:** Use fallbacks, mark as "data not available"

---

## Code Flow Summary

```python
# Entry point: Insurer Platform calls enrichment API
POST /api/v1/enrich-patient-comprehensive
{
  "zip_code": "94103",
  "age": 65,
  "chronic_conditions": ["diabetes"],
  ...
}

↓

# Enrichment API orchestrates data fetching
enrichment_service = DataEnrichmentService()

# Step 1: Get FIPS codes
county_info = await enrichment_service.get_county_from_zip("94103")
# → state_fips: "06", county_fips: "075"

# Step 2: Fetch all Census data in parallel
acs_data = await enrichment_service.get_census_data("94103")
sahie_data = await enrichment_service.get_sahie_data("06", "075")
saipe_data = await enrichment_service.get_saipe_data("06", "075")
cre_data = await enrichment_service.get_cre_data("06", "075")
zbp_data = await enrichment_service.get_zbp_data("94103")

# Step 3: Calculate derived metrics
metrics = enrichment_service.calculate_derived_metrics(acs_data)

# Step 4: Calculate area risk
area_stats = enrichment_service.get_area_health_statistics(
    census_data=acs_data,
    zbp_data=zbp_data,
    sahie_data=sahie_data,
    saipe_data=saipe_data,
    cre_data=cre_data
)

# Step 5: Return enriched data
return {
    "census_data": acs_data,
    "derived_metrics": metrics,
    "area_statistics": area_stats,
    "zbp_data": zbp_data,
    "social_determinants": {...},
    "insurance_analytics": {...}
}
```

---

## Conclusion

The system uses a sophisticated **multi-source data fetching strategy** that:

✅ **Starts with just a ZIP code** and progressively enriches  
✅ **Queries 5 different Census APIs** for comprehensive data  
✅ **Combines geographic lookups** (Zippopotam, FCC) for FIPS resolution  
✅ **Handles missing data gracefully** with fallbacks  
✅ **Calculates area-level risk scores** from combined data sources  
✅ **Provides ZIP-level granularity** where possible (ACS, ZBP)  
✅ **Supplements with county-level data** for insurance, poverty, vulnerability  

**Key Insight:** By combining **7 different data sources**, the system builds a comprehensive picture of a patient's area-level risk factors that would be impossible to obtain from any single Census API alone.

---

**Document Version:** 1.0  
**Last Updated:** December 17, 2025  
**Author:** System Analysis  
**Status:** Complete Technical Documentation
