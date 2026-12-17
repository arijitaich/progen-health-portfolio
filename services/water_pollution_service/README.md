# Water Pollution Data Service

Fetches historical water quality and pollution data for the last 20 years for any US ZIP code.

## Data Sources

### Primary - Real Data
- **USGS Water Services API**: Real water quality measurements from USGS monitoring stations (streams, groundwater, springs)
  - pH, dissolved oxygen, temperature, conductivity, turbidity
  - Nitrate, nitrite levels
  - Located within 25-mile radius of ZIP centroid

### Secondary - Modeled Data  
- **EPA Regional Model**: Regional estimates based on EPA water quality assessments, geology, land use patterns
  - Generated for years/months without real monitoring data
  - Calibrated to regional baselines (Northeast, Southeast, Midwest, Southwest, West, Pacific)

### Planned Future Sources
- EPA ECHO (Enforcement & Compliance) - Drinking water violations
- EPA Water Quality Portal (WQP) - Comprehensive water quality database
- EPA SDWIS - Safe Drinking Water Information System

## Key Water Quality Parameters

### Physical Parameters
| Parameter | Unit | EPA Limit | Health Impact |
|-----------|------|-----------|---------------|
| pH | - | 6.5-8.5 | Affects metal solubility |
| Turbidity | NTU | 4 | Indicates contamination |
| Dissolved Oxygen | mg/L | >5 | Ecosystem health |
| Temperature | °C | Varies | Affects all parameters |
| Conductivity | µS/cm | - | Mineral content |

### Contaminants
| Contaminant | Unit | EPA MCL | Health Concern |
|-------------|------|---------|----------------|
| Lead | ppb | 15* | Neurodevelopmental |
| Arsenic | ppb | 10 | Carcinogenic |
| Nitrate | mg/L | 10 | Blue baby syndrome |
| Nitrite | mg/L | 1 | Blue baby syndrome |
| Mercury | ppb | 2 | Neurological |
| Copper | ppb | 1300* | GI effects |
| Fluoride | mg/L | 4 | Bone disease |

*Action level, not MCL

### Bacteria
| Organism | Unit | EPA Standard |
|----------|------|--------------|
| Total Coliform | CFU/100mL | 0 (presence/absence) |
| E. coli | CFU/100mL | 0 (presence/absence) |

## Water Quality Index (WQI)

Composite score 0-100 based on weighted parameters:
- **90-100**: Excellent
- **70-89**: Good  
- **50-69**: Fair
- **25-49**: Poor
- **0-24**: Very Poor

## Usage

### Fetch Water Quality Data
```bash
cd services/water_pollution_service

# Fetch 20 years of data for ZIP 10001
python water_service.py 10001

# Fetch 10 years for a different ZIP
python water_service.py 90210 10
```

### Analyze Patterns
```bash
# After fetching data
python analyze_patterns.py 10001
```

### Batch Processing
```bash
# Multiple ZIP codes
python store_water_data.py "10001,90210,60601" 20
```

## Output Files

- `water_data_{zip_code}.json` - Raw water quality data
- `water_analysis_{zip_code}.json` - Analysis results

## API Response Structure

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
    "end_year": 2025,
    "total_months": 240
  },
  "sources_status": {
    "USGS Water Services": {"status": "success", "records": 48, "data_type": "actual measurements"},
    "EPA Regional Model": {"status": "success", "records": 192, "data_type": "modeled estimates"}
  },
  "water_quality_records": [...],
  "summary": {
    "overall": {...},
    "annual_stats": {...},
    "contaminant_status": {...},
    "health_risk_assessment": {...}
  }
}
```

## Healthcare Integration

### Vulnerable Populations
- **Infants**: Nitrate/nitrite → methemoglobinemia risk
- **Children**: Lead → developmental delays
- **Pregnant women**: Lead, mercury → fetal development
- **Elderly/immunocompromised**: Bacterial contamination

### Disease Correlations
- Lead exposure → neurological conditions, developmental delays
- Arsenic → bladder, lung, skin cancers
- Nitrate → methemoglobinemia (blue baby syndrome)
- Bacteria → gastrointestinal illness

### Risk Assessment
Automatic risk scoring based on:
- Contaminant levels vs EPA MCLs
- Exceedance frequency
- Overall Water Quality Index

## Data Limitations

1. **USGS Coverage**: Monitoring stations not uniformly distributed
2. **25-mile radius**: Data from nearest available station
3. **Temporal gaps**: Some years may have modeled data only
4. **Municipal vs Source**: Measures source water, not tap water
5. **Treatment not reflected**: Data doesn't account for water treatment

## Related Services

- [Climate Data Service](../climate_data_service/README.md) - Weather/climate data
- [Pollution Data Service](../pollution_data_service/README.md) - Air quality data
- [Outbreak Data Service](../outbreak_data_service/README.md) - Disease outbreak data
