"""
ProGen Health Adherence Platform - Batch Upload Router
CSV batch processing endpoints
"""
import io
import csv
import hashlib
import json
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import httpx

from database import get_db, async_session
from models import User, Patient, BatchUpload, AdherenceAssessment, UploadStatus, RiskLevel
from schemas import BatchUploadResponse, BatchUploadProgress
from auth import get_current_active_user
from config import settings

router = APIRouter(prefix="/api/batch", tags=["Batch Processing"])

# ============ ENRICHMENT CACHE ============
# Cache enrichment results by unique patient profile hash
# This dramatically speeds up batch uploads with similar patients
_enrichment_cache: Dict[str, Dict[str, Any]] = {}


def generate_cache_key(zip_code: str, gender: str, chronic_conditions: List[str], 
                       current_medications: List[str], insurance_type: str) -> str:
    """
    Generate a unique cache key based on patient profile.
    Only these fields determine the enrichment result.
    """
    # Sort lists to ensure consistent ordering
    sorted_conditions = sorted([c.lower().strip() for c in chronic_conditions if c])
    sorted_medications = sorted([m.lower().strip() for m in current_medications if m])
    
    # Create a canonical string representation
    profile = {
        "zip_code": (zip_code or "").strip(),
        "gender": (gender or "").lower().strip(),
        "chronic_conditions": sorted_conditions,
        "current_medications": sorted_medications,
        "insurance_type": (insurance_type or "").lower().strip()
    }
    
    # Generate hash
    profile_str = json.dumps(profile, sort_keys=True)
    return hashlib.sha256(profile_str.encode()).hexdigest()[:16]


def get_cached_enrichment(cache_key: str) -> Optional[Dict[str, Any]]:
    """Get enrichment data from cache if available"""
    return _enrichment_cache.get(cache_key)


def cache_enrichment(cache_key: str, enrichment_data: Dict[str, Any]) -> None:
    """Store enrichment data in cache"""
    _enrichment_cache[cache_key] = enrichment_data


def get_cache_stats() -> Dict[str, int]:
    """Get cache statistics"""
    return {
        "cached_profiles": len(_enrichment_cache),
        "estimated_memory_kb": len(json.dumps(_enrichment_cache)) // 1024
    }


def clear_enrichment_cache() -> int:
    """Clear the enrichment cache, returns number of items cleared"""
    count = len(_enrichment_cache)
    _enrichment_cache.clear()
    return count


def map_risk_level(risk_string: str) -> RiskLevel:
    """Map risk level string to enum"""
    mapping = {
        "critical": RiskLevel.CRITICAL,
        "high": RiskLevel.HIGH,
        "medium": RiskLevel.MEDIUM,
        "moderate": RiskLevel.MEDIUM,
        "low": RiskLevel.LOW
    }
    return mapping.get(risk_string.lower(), RiskLevel.MEDIUM)


async def call_enrichment_with_retry(client: httpx.AsyncClient, url: str, data: dict, max_retries: int = 3):
    """Call enrichment API with retry logic and exponential backoff"""
    import asyncio
    
    for attempt in range(max_retries):
        try:
            response = await client.post(url, json=data)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPStatusError, httpx.RequestError, httpx.TimeoutException) as e:
            if attempt < max_retries - 1:
                # Exponential backoff: 2s, 4s, 8s
                wait_time = 2 ** (attempt + 1)
                print(f"Enrichment API call failed (attempt {attempt + 1}/{max_retries}), retrying in {wait_time}s... Error: {str(e)[:100]}")
                await asyncio.sleep(wait_time)
            else:
                raise e
    return None


async def process_batch_upload(batch_id: int, user_id: int, records: List[dict]):
    """Background task to process batch upload - ONLY creates patient records, NO enrichment"""
    import asyncio
    
    async with async_session() as db:
        # Get batch record
        result = await db.execute(select(BatchUpload).where(BatchUpload.id == batch_id))
        batch = result.scalar_one_or_none()
        
        if not batch:
            return
        
        batch.status = UploadStatus.PROCESSING
        await db.commit()
        
        processed = 0
        failed = 0
        results = []
        
        print(f"Batch {batch_id}: Starting import of {len(records)} patient records (no enrichment)...")
        
        for i, record in enumerate(records):
            try:
                # Parse conditions and medications
                chronic_conditions = record.get("chronic_conditions", "").split(",") if record.get("chronic_conditions") else []
                chronic_conditions = [c.strip() for c in chronic_conditions if c.strip()]
                current_medications = record.get("current_medications", "").split(",") if record.get("current_medications") else []
                current_medications = [m.strip() for m in current_medications if m.strip()]
                
                # Create patient without enrichment
                patient = Patient(
                    user_id=user_id,
                    external_id=record.get("external_id") or record.get("patient_id"),
                    first_name=record.get("first_name", "Unknown"),
                    last_name=record.get("last_name", "Unknown"),
                    zip_code=record.get("zip_code"),
                    gender=record.get("gender"),
                    insurance_type=record.get("insurance_type"),
                    chronic_conditions=chronic_conditions,
                    current_medications=current_medications,
                    # Leave risk assessment fields empty - will be filled by enrichment queue
                    risk_level=None,
                    risk_score=None,
                    adherence_segment=None,
                    enrichment_data={}
                )
                
                db.add(patient)
                await db.commit()
                await db.refresh(patient)
                
                processed += 1
                results.append({
                    "patient_id": patient.id,
                    "external_id": patient.external_id,
                    "status": "imported",
                    "message": "Patient imported - awaiting enrichment"
                })
                
                # Log progress every 50 patients
                if processed % 50 == 0:
                    print(f"Batch {batch_id}: Imported {processed}/{len(records)} patients | Failed: {failed}")
                
            except Exception as e:
                failed += 1
                results.append({
                    "external_id": record.get("external_id") or record.get("patient_id"),
                    "status": "failed",
                    "error": str(e)
                })
                print(f"Batch {batch_id}: Failed to import patient {record.get('external_id')}: {str(e)[:100]}")
            
            # Update progress
            batch.processed_records = processed
            batch.failed_records = failed
            await db.commit()
        
        # Mark as completed
        batch.status = UploadStatus.COMPLETED if failed == 0 else UploadStatus.COMPLETED_WITH_ERRORS
        batch.results = results
        
        print(f"Batch {batch_id}: IMPORT COMPLETED - {processed} patients imported, {failed} failed")
        print(f"Batch {batch_id}: Use the Enrichment Queue to analyze patient risk profiles")
        
        from datetime import datetime
        batch.completed_at = datetime.utcnow()
        await db.commit()


@router.post("/upload", response_model=BatchUploadResponse)
async def upload_csv(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Upload a CSV file for batch patient processing
    
    Expected CSV columns:
    - external_id or patient_id (optional)
    - first_name
    - last_name
    - zip_code (required)
    - age (optional)
    - gender (optional)
    - chronic_conditions (optional, comma-separated)
    - current_medications (optional, comma-separated)
    - insurance_type (optional)
    """
    if not file.filename.endswith('.csv'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a CSV"
        )
    
    # Read and parse CSV
    contents = await file.read()
    try:
        decoded = contents.decode('utf-8')
        reader = csv.DictReader(io.StringIO(decoded))
        records = list(reader)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse CSV: {str(e)}"
        )
    
    if not records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file is empty"
        )
    
    # Validate required columns
    required_columns = ['zip_code']
    missing_columns = [col for col in required_columns if col not in records[0].keys()]
    if missing_columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required columns: {missing_columns}"
        )
    
    # Create batch upload record
    batch = BatchUpload(
        user_id=current_user.id,
        filename=file.filename,
        total_records=len(records),
        status=UploadStatus.PENDING
    )
    
    db.add(batch)
    await db.commit()
    await db.refresh(batch)
    
    # Start background processing
    background_tasks.add_task(process_batch_upload, batch.id, current_user.id, records)
    
    return batch


@router.get("/uploads", response_model=List[BatchUploadResponse])
async def list_uploads(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    List all batch uploads for the current user
    """
    result = await db.execute(
        select(BatchUpload)
        .where(BatchUpload.user_id == current_user.id)
        .order_by(BatchUpload.created_at.desc())
    )
    uploads = result.scalars().all()
    return uploads


@router.get("/uploads/{batch_id}", response_model=BatchUploadResponse)
async def get_upload(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get details of a specific batch upload
    """
    result = await db.execute(
        select(BatchUpload).where(
            BatchUpload.id == batch_id,
            BatchUpload.user_id == current_user.id
        )
    )
    batch = result.scalar_one_or_none()
    
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Batch upload not found"
        )
    
    return batch


@router.get("/uploads/{batch_id}/progress", response_model=BatchUploadProgress)
async def get_upload_progress(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get progress of a batch upload
    """
    result = await db.execute(
        select(BatchUpload).where(
            BatchUpload.id == batch_id,
            BatchUpload.user_id == current_user.id
        )
    )
    batch = result.scalar_one_or_none()
    
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Batch upload not found"
        )
    
    progress_pct = (batch.processed_records / batch.total_records * 100) if batch.total_records > 0 else 0
    
    return BatchUploadProgress(
        batch_id=batch.id,
        status=batch.status.value,
        total=batch.total_records,
        processed=batch.processed_records,
        failed=batch.failed_records,
        progress_percentage=round(progress_pct, 1)
    )


@router.get("/uploads/{batch_id}/results")
async def get_upload_results(
    batch_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get detailed results of a completed batch upload
    """
    result = await db.execute(
        select(BatchUpload).where(
            BatchUpload.id == batch_id,
            BatchUpload.user_id == current_user.id
        )
    )
    batch = result.scalar_one_or_none()
    
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Batch upload not found"
        )
    
    return {
        "batch_id": batch.id,
        "filename": batch.filename,
        "status": batch.status.value,
        "total_records": batch.total_records,
        "processed_records": batch.processed_records,
        "failed_records": batch.failed_records,
        "results": batch.results or [],
        "completed_at": batch.completed_at
    }


@router.delete("/uploads/{batch_id}")
async def delete_batch_upload(
    batch_id: int,
    delete_patients: bool = True,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Delete a batch upload record and optionally all associated patients
    
    Args:
        batch_id: The batch upload ID to delete
        delete_patients: If True, also delete all patients created by this batch (default: True)
    """
    # Get batch record
    result = await db.execute(
        select(BatchUpload).where(
            BatchUpload.id == batch_id,
            BatchUpload.user_id == current_user.id
        )
    )
    batch = result.scalar_one_or_none()
    
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Batch upload not found"
        )
    
    deleted_patients = 0
    
    # Delete associated patients if requested
    if delete_patients and batch.results:
        # Get patient IDs from results
        patient_ids = [
            r.get("patient_id") 
            for r in batch.results 
            if r.get("status") == "success" and r.get("patient_id")
        ]
        
        if patient_ids:
            # Delete assessments first (foreign key constraint)
            await db.execute(
                AdherenceAssessment.__table__.delete().where(
                    AdherenceAssessment.patient_id.in_(patient_ids)
                )
            )
            
            # Delete patients
            delete_result = await db.execute(
                Patient.__table__.delete().where(
                    Patient.id.in_(patient_ids)
                )
            )
            deleted_patients = delete_result.rowcount
    
    # Delete the batch record
    await db.delete(batch)
    await db.commit()
    
    return {
        "message": "Batch upload deleted successfully",
        "batch_id": batch_id,
        "deleted_patients": deleted_patients
    }


@router.get("/cache/stats")
async def get_enrichment_cache_stats(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get statistics about the enrichment cache
    """
    stats = get_cache_stats()
    return {
        "cached_profiles": stats["cached_profiles"],
        "estimated_memory_kb": stats["estimated_memory_kb"],
        "description": "Unique patient profiles cached for faster batch processing"
    }


@router.delete("/cache/clear")
async def clear_cache(
    current_user: User = Depends(get_current_active_user)
):
    """
    Clear the enrichment cache
    """
    cleared = clear_enrichment_cache()
    return {
        "message": "Enrichment cache cleared",
        "profiles_cleared": cleared
    }
