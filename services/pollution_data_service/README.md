# ProGen Health - Environmental Pollution Data Service

Fetches historical ground/air/water pollution and contamination data for any US ZIP code for the last 20 years.

## Data Sources

| Source | Type | Coverage | API Key Required |
|--------|------|----------|------------------|
| OpenAQ | Air quality measurements | Global, 2015-present | No (free) |
| EPA Regional Estimates | Modeled air quality | US, all years | No |
| EPA SEMS/Superfund | Contaminated sites | US | No |
| EPA TRI | Toxic releases | US, 2000-present | No |

## Features

- **Air Quality Data**: PM2.5, PM10, Ozone, NO2, SO2, CO measurements
- **AQI Tracking**: Air Quality Index with category breakdowns
- **Contaminated Sites**: Superfund and brownfield sites within radius
- **Toxic Release Inventory**: Industrial pollution releases nearby
- **Health Risk Assessment**: Automated risk scoring and recommendations
- **Trend Analysis**: Pollution trends over time

## Installation

```bash
pip install aiohttp
```

## Usage

### Command Line

```bash
# Test with default ZIP (10001 - New York)
python pollution_service.py

# Test with specific ZIP code
python pollution_service.py 90210

# Specify number of years
python pollution_service.py 10001 10
```

### API Integration

```python
from pollution_service import PollutionDataService

async with PollutionDataService() as service:
    result = await service.get_pollution_history(
        zip_code="10001",
        years=20,
        include_sites=True,
        include_tri=True,
        radius_miles=10
    )
```

## Output Structure

```json
{
  "zip_code": "10001",
  "location": {...},
  "period": {...},
  "sources_status": {...},
  "air_quality_records": [
    {
      "zip_code": "10001",
      "year": 2023,
      "month": 6,
      "aqi_avg": 48,
      "pm25_avg": 10.5,
      "ozone_avg": 45,
      "source": "OpenAQ",
      "data_quality": "complete"
    }
  ],
  "contaminated_sites": [
    {
      "site_name": "Example Superfund Site",
      "site_type": "superfund",
      "distance_miles": 3.2,
      "health_risk_level": "high",
      "contaminants": ["Lead", "PCBs"]
    }
  ],
  "toxic_releases": [...],
  "summary": {
    "air_quality": {...},
    "contaminated_sites": {...},
    "health_risk_assessment": {
      "risk_level": "moderate",
      "risk_factors": [...],
      "recommendations": [...]
    }
  }
}
```

## Air Quality Index (AQI) Categories

| AQI Range | Category | Health Implications |
|-----------|----------|---------------------|
| 0-50 | Good | Air quality is satisfactory |
| 51-100 | Moderate | Acceptable; moderate concern for sensitive groups |
| 101-150 | Unhealthy for Sensitive Groups | Sensitive groups may experience health effects |
| 151-200 | Unhealthy | Everyone may begin to experience health effects |
| 201-300 | Very Unhealthy | Health warnings; everyone may experience effects |
| 301-500 | Hazardous | Emergency conditions; entire population affected |

## Key Pollutants Tracked

| Pollutant | Code | Unit | Health Impact |
|-----------|------|------|---------------|
| PM2.5 | 88101 | µg/m³ | Respiratory, cardiovascular disease |
| PM10 | 81102 | µg/m³ | Respiratory irritation |
| Ozone (O3) | 44201 | ppb | Respiratory inflammation |
| NO2 | 42602 | ppb | Respiratory infections |
| SO2 | 42401 | ppb | Respiratory irritation |
| CO | 42101 | ppm | Cardiovascular effects |

## Healthcare Applications

- **Respiratory Disease Correlation**: Track pollution vs. asthma/COPD rates
- **Environmental Exposure Assessment**: Identify patients near contaminated sites
- **Air Quality Alerts**: Notify sensitive patients during poor air quality days
- **Cancer Risk Factors**: Monitor proximity to known carcinogen sources
- **Prenatal Care**: Assess environmental risks for pregnant patients
- **Pediatric Health**: Evaluate pollution exposure for children

## Notes

- **OpenAQ** provides actual monitoring station data where available
- **EPA Regional Estimates** fill gaps where no monitors exist
- **Contaminated sites** search uses EPA SEMS database
- **TRI data** tracks industrial pollution releases by facility
- **Health risk** is automatically assessed based on all data sources
- **Radius search** default is 10 miles; adjust based on population density
