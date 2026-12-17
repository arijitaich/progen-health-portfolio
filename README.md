# ProGen Health AI

A prototype that combines US Census, climate, pollution and disease data by ZIP code to explore how social and environmental conditions relate to health risk and medication adherence. It was designed with US health insurers in mind.

**This is a portfolio project, not a product.** It is not in use by any insurer, is not a medical device, and should not be used for decisions about real patients.

## What's in here

| Folder | Contents |
|---|---|
| `insurer-platform/` | Web app: FastAPI backend, Flask frontend, login, patient records, batch CSV upload, dashboards, alerts and reports |
| `services/enrichment_api/` | API that adds Census-based social and economic data for a ZIP code |
| `services/climate_data_service/`, `pollution_data_service/`, `water_pollution_service/`, `outbreak_data_service/` | Collectors for environmental and disease data |
| `services/background-process/` | Bulk import and gap-filling for climate and air quality data |
| `services/ml_disease_prediction/` | Disease prediction experiments and saved models |
| `references/` | Reference copy of the enrichment API |

**Built with:** Python, FastAPI, Flask, SQLAlchemy, SQLite, scikit-learn, pandas and Google Gemini.

## Limitations

- **Area-level, not personal.** Most signals describe a ZIP code or county, so two very different patients in the same area can get similar results. Useful individual predictions would need pharmacy refill or claims data.
- **Accuracy is not independently validated.** The chronic disease estimates are calibrated to CDC PLACES figures, so comparing them with those same figures does not measure real predictive accuracy.
- **Some data is synthetic or modeled.** The outbreak training data is generated from assumed correlations, and parts of the pollution and water data are regional estimates rather than measurements.
- **Some output is AI-generated.** Gemini is used to look up and summarize information, which can be wrong.
- **Not security-reviewed.** Do not load real patient data into it.

## Running it

The multi-gigabyte database and raw datasets are not included, so features that depend on them will not work until you collect the data yourself. See `insurer-platform/README.md` and the README in each service for setup.

Set these as environment variables, as needed:

| Variable | Used for |
|---|---|
| `SECRET_KEY` | Signing logins. Without it, a random key is created each time the app starts |
| `CENSUS_API_KEY` | Census data |
| `GEMINI_API_KEY` | Gemini features |
| `GOOGLE_MAPS_API_KEY` | Maps and places |
| `NOAA_API_KEY` | NOAA climate data (optional) |
| `TYCHO_API_KEY` | Project Tycho disease history (optional) |

The saved models are Python pickle files. Only load pickle files from sources you trust.

## What I learned

Public data alone makes for generic reports. The next step would not have been more features, but talking to potential buyers earlier and finding a partner with real adherence data.
