"""
ProGen Health Adherence Platform - Main FastAPI Application
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import init_db
from routers import (
    auth_router,
    patients_router,
    batch_router,
    dashboard_router,
    reports_router,
    alerts_router,
    geo_router,
    benchmarks_router,
    claims_router,
    stars_router,
    briefings_router,
    enrichment_queue_router,
    predictive_router
)
from services.enrichment_queue import restore_running_queues


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events"""
    # Startup
    print(f"Starting {settings.app_name}...")
    await init_db()
    print("Database initialized")
    
    # Restore any running enrichment queues
    import asyncio
    asyncio.create_task(restore_running_queues())
    print("Enrichment queue restoration scheduled")
    
    yield
    # Shutdown
    print("Shutting down...")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    description="AI-Powered Patient Risk Stratification and Adherence Analytics Platform for Health Insurers",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_router)
app.include_router(patients_router)
app.include_router(batch_router)
app.include_router(dashboard_router)
app.include_router(reports_router)
app.include_router(alerts_router)
app.include_router(geo_router)
app.include_router(benchmarks_router)
app.include_router(claims_router)
app.include_router(stars_router)
app.include_router(briefings_router)
app.include_router(enrichment_queue_router)
app.include_router(predictive_router)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": settings.app_name,
        "version": "3.0.0",
        "status": "running",
        "docs": "/docs",
        "features": [
            "🎯 AI Disease Prediction (calibrated to CDC PLACES)",
            "📊 Population Health Intelligence",
            "💰 Predictive Cost Modeling",
            "🔍 Care Gap Identification",
            "📈 Executive Dashboards",
            "⭐ HEDIS/Stars Optimization",
            "🏥 Patient Risk Stratification",
            "🌍 Geographic Risk Mapping",
            "💊 Medication Adherence (PDC)",
            "📋 Weekly Intelligence Briefings",
            "🧮 ROI Calculator",
            "🗺️ SDOH Enrichment"
        ],
        "enterprise_tier": "Premium",
        "data_sources": [
            "CDC PLACES 2024",
            "CDC USRDS 2023",
            "Census ACS 5-Year",
            "Google Maps Platform",
            "Gemini AI Web Search"
        ]
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8003,
        reload=settings.debug
    )
