# ProGen Health - Outbreak Data Service

Integrates multiple open-source disease outbreak data sources and maps them to ZIP code level.

## Data Sources

| Source | Type | Granularity | Years Available |
|--------|------|-------------|-----------------|
| CDC FluView | Influenza surveillance | State/Region | 1997-present |
| CDC NNDSS | Notifiable diseases | State | Weekly updates |
| Project Tycho | Historical diseases | State/City | 1888-2014 |
| ProMED-mail | Real-time alerts | Various | 2006-present |
| CDC COVID-19 | COVID cases | State/County | 2020-2023 |

## Usage

```bash
# Test with default ZIP (10001 - New York)
python outbreak_service.py

# Test with specific ZIP code
python outbreak_service.py 90210
```

## API Integration

```python
from outbreak_service import OutbreakDataService

async with OutbreakDataService() as service:
    result = await service.get_outbreak_history(
        zip_code="10001",
        years=5,
        include_realtime=True
    )
```

## Output Structure

```json
{
  "zip_code": "10001",
  "county": "New York County",
  "state": "New York",
  "sources_status": {...},
  "records": [...],
  "summary": {
    "top_diseases": [...],
    "cases_by_year": {...}
  }
}
```

## Notes

- **ZIP-level estimation**: Most data is at state/county level. ZIP-level numbers are estimated using population ratios.
- **Confidence levels**: Records marked as "high" are direct data; "medium" is county-estimated; "low" is state-estimated.
- **Project Tycho**: Requires API registration for full historical data access.
- **Rate limits**: CDC APIs have rate limits. For bulk processing, add delays between requests.
