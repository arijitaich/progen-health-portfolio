"""
ProGen Health Adherence Platform - Routers Package
"""
from .auth import router as auth_router
from .patients import router as patients_router
from .batch import router as batch_router
from .dashboard import router as dashboard_router
from .reports import router as reports_router
from .alerts import router as alerts_router
from .geo import router as geo_router
from .benchmarks import router as benchmarks_router
from .claims import router as claims_router
from .stars import router as stars_router
from .briefings import router as briefings_router
from .enrichment_queue import router as enrichment_queue_router
from .predictive import router as predictive_router

__all__ = [
    "auth_router",
    "patients_router", 
    "batch_router",
    "dashboard_router",
    "reports_router",
    "alerts_router",
    "geo_router",
    "benchmarks_router",
    "claims_router",
    "stars_router",
    "briefings_router",
    "enrichment_queue_router",
    "predictive_router"
]
