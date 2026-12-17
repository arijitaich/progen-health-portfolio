# ProGen Health - Background Data Fetch Service

## Overview

This service orchestrates the fetching of 20 years of environmental data for all ZIP codes in the database. It intelligently only fetches data that is missing, making it efficient for incremental updates.

## Data Types

### 1. Climate Data (`climate_monthly_data`)
- **Source**: Open-Meteo Historical Weather API
- **Data Range**: 2005 - Present
- **Metrics**: Temperature, precipitation, humidity, wind, UV index, extreme weather events
- **Quality**: Real measured data from weather stations/satellites

### 2. Air Pollution Data (`pollution_monthly_data`)
- **Source**: 
  - 2022-Present: Open-Meteo CAMS API (real satellite data)
  - 2005-2021: EPA Regional Model (estimated)
- **Metrics**: PM2.5, PM10, Ozone, NO2, SO2, CO, VOCs, Heavy Metals, PAHs
- **Quality**: Real data from 2022+, modeled estimates pre-2022

### 3. Water Quality Data (`water_monthly_data`)
- **Source**: EPA Regional Model
- **Metrics**: pH, dissolved oxygen, nitrates, bacteria, heavy metals, PFAS
- **Quality**: Modeled based on regional baselines and seasonal patterns

## Usage

### Full Fetch (All ZIP Codes, All Data Types)
```bash
python orchestrator.py
```

### Fetch Specific ZIP Codes
```bash
python orchestrator.py --zip-codes 10001 90210 33139
```

### Fetch Limited Number of ZIPs (for testing)
```bash
python orchestrator.py --limit 100
```

### Skip Specific Data Types
```bash
python orchestrator.py --skip-climate --skip-water
```

### Custom Date Range
```bash
python orchestrator.py --start-year 2010
```

### View Database Statistics Only
```bash
python orchestrator.py --stats-only
```

## Command Line Options

| Option | Description | Default |
|--------|-------------|---------|
| `--start-year` | Start year for data fetch | 2005 |
| `--batch-size` | Number of ZIPs to process per batch | 100 |
| `--zip-codes` | Specific ZIP codes to process | All |
| `--limit` | Limit number of ZIPs to process | None |
| `--skip-climate` | Skip climate data fetch | False |
| `--skip-pollution` | Skip pollution data fetch | False |
| `--skip-water` | Skip water data fetch | False |
| `--stats-only` | Only show database statistics | False |

## Database Tables Created

- `climate_monthly_data` - Monthly climate records
- `pollution_monthly_data` - Monthly air pollution records
- `water_monthly_data` - Monthly water quality records
- `ground_pollution_data` - Annual ground contamination data
- `data_fetch_progress` - Tracks fetch progress per ZIP
- `fetch_run_log` - Logs each fetch run

## Logs

All logs are saved to `logs/` directory:
- `fetch_run_YYYYMMDD_HHMMSS.log` - Detailed execution log
- `results_RUNID.json` - JSON results summary

## Expected Data Volume

For 33,791 ZIP codes × 240 months (20 years):
- ~8.1 million records per data type
- ~24.3 million total records

**Note**: Climate data requires API calls and will take significant time. Water and pollution (modeled) data can be generated locally much faster.

## Smart Incremental Fetching

The service automatically:
1. Checks which months already exist in the database
2. Only fetches missing months
3. Tracks progress in `data_fetch_progress` table

Running the service multiple times will only fetch new data.

## Architecture

```
background-process/
├── orchestrator.py      # Main coordinator
├── db_schema.py         # Database tables & utilities
├── climate_fetcher.py   # Climate data fetcher
├── pollution_fetcher.py # Air pollution fetcher
├── water_fetcher.py     # Water quality fetcher
└── logs/                # Execution logs
```
