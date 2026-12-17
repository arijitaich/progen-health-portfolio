# ProGen Health - Climate Data Service

Fetches month-by-month historical climate/weather data for any US ZIP code for the last 20 years.

## Data Sources

| Source | Type | Coverage | API Key Required |
|--------|------|----------|------------------|
| Open-Meteo | Historical weather archive | Global, 1940-present | No (free) |
| NOAA CDO | Station-based climate data | US, 1880s-present | Yes (free registration) |

## Features

- **Month-by-month data**: Temperature, precipitation, humidity, wind, snow
- **Heating/Cooling Degree Days**: HDD and CDD calculations for energy analysis
- **Climate normals**: Monthly averages over the 20-year period
- **Trend analysis**: Temperature and precipitation trends per decade
- **ZIP code mapping**: Automatic coordinate lookup from ZIP codes

## Installation

```bash
pip install aiohttp
```

## Usage

### Command Line

```bash
# Test with default ZIP (10001 - New York)
python climate_service.py

# Test with specific ZIP code
python climate_service.py 90210

# Specify number of years
python climate_service.py 10001 10
```

### API Integration

```python
from climate_service import ClimateDataService

async with ClimateDataService() as service:
    result = await service.get_climate_history(
        zip_code="10001",
        years=20,
        use_noaa=True,
        use_open_meteo=True
    )
```

### Optional: NOAA API Key

For more accurate station-based data, register for a free NOAA API key:
1. Visit: https://www.ncdc.noaa.gov/cdo-web/token
2. Set environment variable: `NOAA_API_KEY=your_key`

## Output Structure

```json
{
  "zip_code": "10001",
  "location": {
    "city": "New York",
    "state": "New York",
    "latitude": 40.7484,
    "longitude": -73.9967
  },
  "period": {
    "start_year": 2005,
    "end_year": 2024,
    "total_months": 240
  },
  "sources_status": {...},
  "records": [
    {
      "zip_code": "10001",
      "year": 2005,
      "month": 1,
      "avg_temp": 32.5,
      "max_temp": 58.0,
      "min_temp": 12.0,
      "total_precipitation": 3.45,
      "precipitation_days": 12,
      "avg_humidity": 65.2,
      "avg_wind_speed": 12.3,
      "snow_depth": 8.5,
      "heating_degree_days": 1005,
      "cooling_degree_days": 0,
      "source": "Open-Meteo",
      "data_quality": "complete"
    }
  ],
  "summary": {
    "overall": {...},
    "monthly_normals": {...},
    "annual_stats": {...},
    "climate_trends": {
      "temperature_trend_per_decade": 0.8,
      "temperature_trend_description": "Increasing by approximately 0.8 °F per decade"
    }
  }
}
```

## Data Fields

| Field | Unit | Description |
|-------|------|-------------|
| avg_temp | °F | Average monthly temperature |
| max_temp | °F | Maximum temperature recorded |
| min_temp | °F | Minimum temperature recorded |
| total_precipitation | inches | Total monthly precipitation |
| precipitation_days | count | Days with measurable precipitation |
| avg_humidity | % | Average relative humidity |
| avg_wind_speed | mph | Average wind speed |
| snow_depth | inches | Total monthly snowfall |
| heating_degree_days | HDD | Heating requirements (base 65°F) |
| cooling_degree_days | CDD | Cooling requirements (base 65°F) |

## Healthcare Applications

- **Respiratory illness correlation**: Track climate patterns vs. asthma/COPD exacerbations
- **Seasonal planning**: Anticipate flu season severity based on weather patterns
- **Heat/cold alerts**: Identify months with extreme temperatures for vulnerable populations
- **Energy costs**: Calculate expected heating/cooling costs for patient assistance programs
- **Medication storage**: Identify temperature extremes affecting drug stability

## Notes

- **Open-Meteo** is the primary data source - free, reliable, no API key needed
- **NOAA CDO** provides station-based data which may be more accurate for specific locations
- Data quality is marked as "complete" if most days in a month have data, "partial" otherwise
- ZIP coordinates are looked up from the database or estimated from ZIP prefix patterns
