"""
ProGen Health Adherence Platform - Enrichment Queue Router
API endpoints for controlling the background enrichment queue
"""
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database import get_db
from models import User, EnrichmentQueue
from auth import get_current_active_user
from services.enrichment_queue import get_queue_manager

router = APIRouter(prefix="/api/enrichment-queue", tags=["Enrichment Queue"])


@router.get("/status")
async def get_queue_status(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Get the current status of the enrichment queue for the logged-in user.
    Returns progress, counts, and current state.
    """
    manager = get_queue_manager(current_user.id)
    return await manager.get_queue_status()


@router.post("/initialize")
async def initialize_queue(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Initialize or reset the enrichment queue.
    Scans all patients and creates queue items for unenriched patients.
    Already enriched patients are marked as skipped.
    """
    manager = get_queue_manager(current_user.id)
    result = await manager.initialize_queue()
    return {
        "message": "Queue initialized successfully",
        **result
    }


@router.post("/start")
async def start_queue(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Start the enrichment queue processor.
    If the queue is paused, this resumes processing.
    If the queue is stopped, this starts from where it left off.
    """
    manager = get_queue_manager(current_user.id)
    status = await manager.start()
    return {
        "message": "Queue started",
        **status
    }


@router.post("/pause")
async def pause_queue(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Pause the enrichment queue processor.
    Processing will stop after the current patient is completed.
    Use /start or /resume to continue processing.
    """
    manager = get_queue_manager(current_user.id)
    status = await manager.pause()
    return {
        "message": "Queue paused",
        **status
    }


@router.post("/resume")
async def resume_queue(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Resume a paused enrichment queue.
    Same as /start but semantically clearer for paused queues.
    """
    manager = get_queue_manager(current_user.id)
    status = await manager.resume()
    return {
        "message": "Queue resumed",
        **status
    }


@router.post("/stop")
async def stop_queue(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Stop the enrichment queue processor completely.
    Progress is preserved and processing can be restarted later.
    """
    manager = get_queue_manager(current_user.id)
    status = await manager.stop()
    return {
        "message": "Queue stopped",
        **status
    }


@router.post("/reset")
async def reset_queue(
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Reset the enrichment queue completely.
    Stops processing if running and re-initializes the queue.
    All progress is lost - use with caution.
    """
    manager = get_queue_manager(current_user.id)
    
    # Stop if running
    await manager.stop()
    
    # Re-initialize
    result = await manager.initialize_queue()
    
    return {
        "message": "Queue reset successfully",
        **result
    }
