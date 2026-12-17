# ProGen Health Adherence Platform

AI-Powered Patient Risk Stratification and Adherence Analytics Platform for Health Insurers.

## Overview

ProGen Health Adherence is a comprehensive platform that enables health insurers to:
- **Risk Stratify Patients** using SDOH (Social Determinants of Health) data
- **Predict Medication Adherence** with AI-powered analytics
- **Identify Care Gaps** and recommend targeted interventions
- **Batch Process** large patient populations
- **Monitor Alerts** for high-risk patients
- **Generate Reports** for population health management

## Architecture

```
insurer-platform/
├── backend/                 # FastAPI Backend (Port 8003)
│   ├── main.py             # FastAPI application entry
│   ├── config.py           # Configuration settings
│   ├── database.py         # SQLAlchemy async database
│   ├── models.py           # Database models
│   ├── schemas.py          # Pydantic schemas
│   ├── auth.py             # JWT authentication
│   └── routers/            # API route handlers
│       ├── auth.py         # Login/Register endpoints
│       ├── patients.py     # Patient CRUD + enrichment
│       ├── batch.py        # CSV batch processing
│       ├── dashboard.py    # Analytics endpoints
│       ├── reports.py      # Report generation
│       └── alerts.py       # Alert management
│
├── frontend/               # Flask Frontend (Port 5000)
│   ├── app.py              # Flask application
│   ├── static/
│   │   ├── css/style.css   # Apple-inspired dark theme
│   │   └── js/main.js      # Frontend JavaScript
│   └── templates/          # Jinja2 templates
│       ├── base.html
│       ├── landing.html
│       ├── login.html
│       ├── register.html
│       ├── dashboard.html
│       ├── patients.html
│       ├── patient_form.html
│       ├── patient_detail.html
│       ├── quick_search.html
│       ├── batch.html
│       ├── alerts.html
│       ├── reports.html
│       ├── analytics.html
│       └── settings.html
│
├── requirements.txt        # Python dependencies
├── setup.bat               # Setup script (Windows)
├── start_backend.bat       # Start backend server
└── start_frontend.bat      # Start frontend server
```

## Prerequisites

- Python 3.10+
- pip (Python package manager)
- Patient Enrichment API running on port 8002

## Quick Start

### 1. Setup

```bash
# Run the setup script
setup.bat

# Or manually:
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Start the Backend

```bash
start_backend.bat

# Or manually:
cd backend
python -m uvicorn main:app --host 0.0.0.0 --port 8003 --reload
```

The FastAPI backend will be available at `http://localhost:8003`
- API Documentation: `http://localhost:8003/docs`
- Health Check: `http://localhost:8003/health`

### 3. Start the Frontend

```bash
start_frontend.bat

# Or manually:
cd frontend
flask run --host 0.0.0.0 --port 5000
```

The Flask frontend will be available at `http://localhost:5000`

### 4. Start the Enrichment API

Make sure the Patient Enrichment API is running on port 8002:
```bash
cd services
python main.py
```

## Features

### 1. Patient Risk Stratification
- Individual patient risk assessment
- SDOH data integration from Census API
- Risk scoring (0-100 scale)
- Risk level classification (Low/Medium/High/Critical)

### 2. Quick Search
- Instant ZIP code lookups
- Real-time enrichment data
- No patient record required

### 3. Batch Processing
- CSV file upload
- Bulk patient processing
- Progress tracking
- Error handling

### 4. Analytics Dashboard
- Population risk distribution
- Trend analysis (7/14/30 days)
- Segment breakdown
- Geographic insights

### 5. Alert System
- Critical risk alerts
- Care gap notifications
- Customizable thresholds
- Email notifications (configurable)

### 6. Reports
- Risk summary reports
- Segment analysis
- Geographic reports
- Intervention effectiveness

## API Endpoints

### Authentication
- `POST /api/auth/register` - Register new insurer
- `POST /api/auth/login` - Login and get JWT token
- `GET /api/auth/me` - Get current user info

### Patients
- `GET /api/patients` - List all patients
- `POST /api/patients` - Create patient
- `GET /api/patients/{id}` - Get patient details
- `PUT /api/patients/{id}` - Update patient
- `DELETE /api/patients/{id}` - Delete patient
- `POST /api/patients/{id}/enrich` - Enrich with risk data
- `POST /api/patients/enrich-direct` - Direct enrichment (no record)

### Batch
- `POST /api/batch/upload` - Upload CSV file
- `GET /api/batch/uploads` - List upload history
- `GET /api/batch/uploads/{id}/progress` - Get processing progress

### Dashboard
- `GET /api/dashboard/stats` - Overall statistics
- `GET /api/dashboard/segments` - Segment analytics
- `GET /api/dashboard/geographic` - Geographic analytics
- `GET /api/dashboard/risk-trends` - Risk trends over time

### Alerts
- `GET /api/alerts` - List all alerts
- `GET /api/alerts/count` - Get unread count
- `PUT /api/alerts/{id}/read` - Mark as read
- `POST /api/alerts/check-risks` - Generate new alerts

### Reports
- `POST /api/reports/generate` - Generate report
- `GET /api/reports/export/{type}` - Export as CSV

## Design System

The platform uses an Apple-inspired dark theme:

### Colors
- Background: `#000000` (body), `#1c1c1e` (panels), `#2c2c2e` (elevated)
- Primary: `#2997ff` (blue)
- Success: `#30d158` (teal)
- Warning: `#ff9f0a` (orange)
- Danger: `#ff453a` (red)
- Accent: `#bf5af2` (purple)

### Typography
- Font Family: Inter (sans-serif)
- Smooth animations and transitions
- Glassmorphic effects

## Environment Variables

Create a `.env` file in the root directory:

```env
# Security
SECRET_KEY=your-secret-key-here

# Database
DATABASE_URL=sqlite+aiosqlite:///./progen_health.db

# Enrichment API
ENRICHMENT_API_URL=http://localhost:8002

# Debug Mode
DEBUG=true
```

## CSV Format for Batch Upload

```csv
external_id,first_name,last_name,date_of_birth,zip_code,gender,insurance_type,chronic_conditions,current_medications
PAT001,John,Doe,1965-03-15,10001,male,medicare,diabetes;hypertension,metformin;lisinopril
PAT002,Jane,Smith,1978-07-22,90210,female,commercial,asthma,albuterol
```

## Tech Stack

### Backend
- **FastAPI** - Modern async Python web framework
- **SQLAlchemy 2.0** - Async ORM
- **SQLite + aiosqlite** - Async database
- **python-jose** - JWT token handling
- **passlib** - Password hashing

### Frontend
- **Flask** - Python web framework
- **Jinja2** - Template engine
- **httpx** - Async HTTP client
- Custom CSS (Apple-inspired dark theme)
- Vanilla JavaScript
