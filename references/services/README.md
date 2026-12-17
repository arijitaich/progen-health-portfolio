# ProGen Healthcare AI - Services

This folder contains the microservices for the ProGen Healthcare AI platform.

## Available Services

### 📍 Patient Data Enrichment API (`enrichment_api/`)

Enriches patient data with comprehensive social determinants of health (SDOH) using real US Census Bureau data.

**Features:**
- ZIP code-based SDOH enrichment
- 5 Census data sources (ACS, SAHIE, SAIPE, CRE, ZBP)
- Medication adherence risk assessment
- Pharmacy desert detection
- Healthcare facility density analysis
- Context-aware transportation assessment

**Port:** 8002  
**Documentation:** See `enrichment_api/README.md`

---

## Quick Start

```bash
cd enrichment_api
.\start.bat
```

The API will be available at http://localhost:8002

---

## API Credentials

API keys are stored in `.env` file (not tracked in git).

**Included credentials:**
- ✅ OpenAI API Key
- ✅ Google Gemini API Key
- ✅ Census API Key (in enrichment_api/.env)

Copy `.env.example` to `.env` and add your keys if needed.

---

## Architecture

```
services/
├── .env                    # Shared API credentials (OpenAI, Gemini)
├── .env.example           # Template for environment variables
├── enrichment_api/        # Patient Data Enrichment API
│   ├── main.py           # FastAPI application
│   ├── config.yaml       # API configuration
│   ├── requirements.txt  # Python dependencies
│   ├── start.bat         # Windows startup script
│   ├── .env              # Census API key
│   └── services/         # Core enrichment logic
│       └── data_enrichment.py
└── README.md             # This file
```

---

## Adding New Services

1. Create a new folder under `services/`
2. Add service-specific documentation
3. Update this README with service details
4. Configure port to avoid conflicts

---

## License

Copyright © 2025 ProGen Healthcare AI. All rights reserved.
