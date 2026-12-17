"""
ProGen Health Adherence Platform - Background Enrichment Queue Service
Manages background processing of patient enrichment with pause/resume capabilities
"""
import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update, func
import httpx

from database import async_session
from models import (
    Patient, User, AdherenceAssessment, RiskLevel,
    EnrichmentQueue, EnrichmentQueueItem,
    EnrichmentQueueStatus, EnrichmentItemStatus
)
from config import settings

# Setup logging
logger = logging.getLogger(__name__)

# Global queue manager instances per user
_queue_managers: Dict[int, 'EnrichmentQueueManager'] = {}


def get_queue_manager(user_id: int) -> 'EnrichmentQueueManager':
    """Get or create a queue manager for a user"""
    if user_id not in _queue_managers:
        _queue_managers[user_id] = EnrichmentQueueManager(user_id)
    return _queue_managers[user_id]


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


class EnrichmentQueueManager:
    """
    Manages the background enrichment queue for a specific user.
    Supports start, pause, resume, and stop operations.
    Persists state to database for recovery after restarts.
    """
    
    def __init__(self, user_id: int):
        self.user_id = user_id
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # Not paused by default
        
    @property
    def is_running(self) -> bool:
        """Check if the queue processor is actively running"""
        return self._task is not None and not self._task.done()
    
    async def get_queue_status(self) -> Dict[str, Any]:
        """Get current queue status from database"""
        async with async_session() as db:
            result = await db.execute(
                select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
            )
            queue = result.scalar_one_or_none()
            
            if not queue:
                return {
                    "status": "stopped",
                    "total_patients": 0,
                    "processed_patients": 0,
                    "failed_patients": 0,
                    "skipped_patients": 0,
                    "pending_patients": 0,
                    "progress_percent": 0,
                    "is_running": False
                }
            
            # Count pending items
            pending_result = await db.execute(
                select(func.count(EnrichmentQueueItem.id)).where(
                    and_(
                        EnrichmentQueueItem.queue_id == queue.id,
                        EnrichmentQueueItem.status == EnrichmentItemStatus.PENDING
                    )
                )
            )
            pending_count = pending_result.scalar() or 0
            
            progress = 0
            if queue.total_patients > 0:
                progress = round((queue.processed_patients + queue.skipped_patients) / queue.total_patients * 100, 1)
            
            return {
                "status": queue.status.value if queue.status else "stopped",
                "total_patients": queue.total_patients,
                "processed_patients": queue.processed_patients,
                "failed_patients": queue.failed_patients,
                "skipped_patients": queue.skipped_patients,
                "pending_patients": pending_count,
                "progress_percent": progress,
                "current_patient_id": queue.current_patient_id,
                "last_processed_patient_id": queue.last_processed_patient_id,
                "started_at": queue.started_at.isoformat() if queue.started_at else None,
                "paused_at": queue.paused_at.isoformat() if queue.paused_at else None,
                "last_error": queue.last_error,
                "is_running": self.is_running
            }
    
    async def initialize_queue(self) -> Dict[str, Any]:
        """Initialize/reset the queue with all unenriched patients"""
        async with async_session() as db:
            # Get or create queue for user
            result = await db.execute(
                select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
            )
            queue = result.scalar_one_or_none()
            
            if not queue:
                queue = EnrichmentQueue(user_id=self.user_id)
                db.add(queue)
                await db.commit()
                await db.refresh(queue)
            
            # Clear existing queue items
            await db.execute(
                EnrichmentQueueItem.__table__.delete().where(
                    EnrichmentQueueItem.queue_id == queue.id
                )
            )
            
            # Get all patients for this user
            patients_result = await db.execute(
                select(Patient).where(Patient.user_id == self.user_id).order_by(Patient.id)
            )
            patients = patients_result.scalars().all()
            
            # Create queue items for each patient
            total = 0
            skipped = 0
            for patient in patients:
                # Check if already enriched (has risk_level and enrichment_data)
                is_enriched = (
                    patient.risk_level is not None and 
                    patient.enrichment_data and 
                    len(patient.enrichment_data) > 0
                )
                
                item = EnrichmentQueueItem(
                    queue_id=queue.id,
                    patient_id=patient.id,
                    status=EnrichmentItemStatus.SKIPPED if is_enriched else EnrichmentItemStatus.PENDING
                )
                db.add(item)
                total += 1
                if is_enriched:
                    skipped += 1
            
            # Update queue stats
            queue.total_patients = total
            queue.processed_patients = 0
            queue.failed_patients = 0
            queue.skipped_patients = skipped
            queue.status = EnrichmentQueueStatus.STOPPED
            queue.last_error = None
            
            await db.commit()
            
            return {
                "total_patients": total,
                "pending_patients": total - skipped,
                "already_enriched": skipped
            }
    
    async def start(self) -> Dict[str, Any]:
        """Start or resume the queue processor"""
        # Reset stop event
        self._stop_event.clear()
        self._pause_event.set()  # Ensure not paused
        
        async with async_session() as db:
            result = await db.execute(
                select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
            )
            queue = result.scalar_one_or_none()
            
            if not queue:
                # Initialize queue first
                await self.initialize_queue()
                result = await db.execute(
                    select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
                )
                queue = result.scalar_one_or_none()
            
            queue.status = EnrichmentQueueStatus.RUNNING
            queue.started_at = datetime.utcnow()
            queue.paused_at = None
            await db.commit()
        
        # Start background task if not already running
        if not self.is_running:
            self._task = asyncio.create_task(self._process_queue())
        
        return await self.get_queue_status()
    
    async def pause(self) -> Dict[str, Any]:
        """Pause the queue processor"""
        self._pause_event.clear()
        
        async with async_session() as db:
            await db.execute(
                update(EnrichmentQueue)
                .where(EnrichmentQueue.user_id == self.user_id)
                .values(
                    status=EnrichmentQueueStatus.PAUSED,
                    paused_at=datetime.utcnow()
                )
            )
            await db.commit()
        
        return await self.get_queue_status()
    
    async def resume(self) -> Dict[str, Any]:
        """Resume a paused queue"""
        return await self.start()
    
    async def stop(self) -> Dict[str, Any]:
        """Stop the queue processor completely"""
        self._stop_event.set()
        self._pause_event.set()  # Unblock any pause waits
        
        # Wait for task to finish
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
        
        async with async_session() as db:
            await db.execute(
                update(EnrichmentQueue)
                .where(EnrichmentQueue.user_id == self.user_id)
                .values(status=EnrichmentQueueStatus.STOPPED)
            )
            await db.commit()
        
        return await self.get_queue_status()
    
    async def _process_queue(self):
        """Main queue processing loop"""
        logger.info(f"Starting enrichment queue processor for user {self.user_id}")
        
        while not self._stop_event.is_set():
            # Wait if paused
            await self._pause_event.wait()
            
            if self._stop_event.is_set():
                break
            
            try:
                # Get next pending item
                async with async_session() as db:
                    result = await db.execute(
                        select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
                    )
                    queue = result.scalar_one_or_none()
                    
                    if not queue:
                        logger.warning(f"Queue not found for user {self.user_id}")
                        break
                    
                    # Get next pending item
                    item_result = await db.execute(
                        select(EnrichmentQueueItem)
                        .where(
                            and_(
                                EnrichmentQueueItem.queue_id == queue.id,
                                EnrichmentQueueItem.status == EnrichmentItemStatus.PENDING
                            )
                        )
                        .order_by(EnrichmentQueueItem.priority.desc(), EnrichmentQueueItem.id)
                        .limit(1)
                    )
                    item = item_result.scalar_one_or_none()
                    
                    if not item:
                        # No more items to process
                        logger.info(f"Queue completed for user {self.user_id}")
                        queue.status = EnrichmentQueueStatus.STOPPED
                        queue.completed_at = datetime.utcnow()
                        await db.commit()
                        break
                    
                    # Get patient
                    patient_result = await db.execute(
                        select(Patient).where(Patient.id == item.patient_id)
                    )
                    patient = patient_result.scalar_one_or_none()
                    
                    if not patient:
                        # Patient deleted, skip
                        item.status = EnrichmentItemStatus.SKIPPED
                        queue.skipped_patients += 1
                        await db.commit()
                        continue
                    
                    # Update status
                    item.status = EnrichmentItemStatus.PROCESSING
                    item.started_at = datetime.utcnow()
                    item.attempts += 1
                    queue.current_patient_id = patient.id
                    await db.commit()
                
                # Process outside of database session to avoid long locks
                success = await self._enrich_patient(patient.id)
                
                # Update item status
                async with async_session() as db:
                    result = await db.execute(
                        select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
                    )
                    queue = result.scalar_one_or_none()
                    
                    item_result = await db.execute(
                        select(EnrichmentQueueItem).where(
                            and_(
                                EnrichmentQueueItem.queue_id == queue.id,
                                EnrichmentQueueItem.patient_id == patient.id
                            )
                        )
                    )
                    item = item_result.scalar_one_or_none()
                    
                    if item:
                        if success:
                            item.status = EnrichmentItemStatus.COMPLETED
                            item.completed_at = datetime.utcnow()
                            queue.processed_patients += 1
                        else:
                            if item.attempts >= 3:
                                item.status = EnrichmentItemStatus.FAILED
                                queue.failed_patients += 1
                            else:
                                item.status = EnrichmentItemStatus.PENDING  # Retry later
                        
                        queue.last_processed_patient_id = patient.id
                        queue.current_patient_id = None
                        await db.commit()
                
                # Small delay between patients to avoid overwhelming the API
                await asyncio.sleep(1.0)
                
            except Exception as e:
                logger.error(f"Error in queue processor for user {self.user_id}: {e}")
                async with async_session() as db:
                    await db.execute(
                        update(EnrichmentQueue)
                        .where(EnrichmentQueue.user_id == self.user_id)
                        .values(last_error=str(e)[:500])
                    )
                    await db.commit()
                # Wait before retrying
                await asyncio.sleep(5.0)
        
        logger.info(f"Enrichment queue processor stopped for user {self.user_id}")
    
    async def _enrich_patient(self, patient_id: int) -> bool:
        """
        Enrich a single patient with comprehensive data.
        Returns True on success, False on failure.
        """
        try:
            async with async_session() as db:
                result = await db.execute(
                    select(Patient).where(Patient.id == patient_id)
                )
                patient = result.scalar_one_or_none()
                
                if not patient:
                    return False
                
                # Prepare enrichment request
                enrichment_request = {
                    "zip_code": patient.zip_code,
                    "gender": patient.gender,
                    "chronic_conditions": patient.chronic_conditions or [],
                    "current_medications": patient.current_medications or [],
                    "insurance_type": patient.insurance_type
                }
                
                # Call enrichment API with long timeout
                async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=30.0)) as client:
                    response = await client.post(
                        f"{settings.enrichment_api_url}/api/v1/enrich-patient-comprehensive",
                        json=enrichment_request
                    )
                    response.raise_for_status()
                    enrichment_data = response.json()
                
                # Update patient with enrichment results
                risk_assessment = enrichment_data.get("risk_assessment", {})
                patient.risk_level = map_risk_level(risk_assessment.get("overall_risk", "medium"))
                patient.risk_score = risk_assessment.get("risk_score", 0.5)
                patient.adherence_segment = enrichment_data.get("insurance_analytics", {}).get("adherence_segment", {}).get("segment")
                patient.enrichment_data = enrichment_data
                patient.updated_at = datetime.utcnow()
                
                # Create assessment record
                assessment = AdherenceAssessment(
                    patient_id=patient.id,
                    overall_risk_level=risk_assessment.get("overall_risk", "medium"),
                    risk_score=risk_assessment.get("risk_score", 0.5),
                    medication_adherence_score=enrichment_data.get("medication_adherence", {}).get("predicted_adherence_score"),
                    care_gap_count=len(enrichment_data.get("care_gaps", {}).get("identified_gaps", [])),
                    sdoh_risk_factors=enrichment_data.get("sdoh_factors", {}).get("risk_factors", []),
                    recommendations=[
                        rec.get("recommendation", "") 
                        for rec in enrichment_data.get("recommendations", {}).get("interventions", [])
                    ],
                    insurance_segment=patient.adherence_segment,
                    assessment_data=enrichment_data
                )
                
                db.add(assessment)
                await db.commit()
                
                logger.info(f"Successfully enriched patient {patient_id}")
                return True
                
        except Exception as e:
            logger.error(f"Failed to enrich patient {patient_id}: {e}")
            
            # Store error in queue item
            async with async_session() as db:
                result = await db.execute(
                    select(EnrichmentQueue).where(EnrichmentQueue.user_id == self.user_id)
                )
                queue = result.scalar_one_or_none()
                
                if queue:
                    await db.execute(
                        update(EnrichmentQueueItem)
                        .where(
                            and_(
                                EnrichmentQueueItem.queue_id == queue.id,
                                EnrichmentQueueItem.patient_id == patient_id
                            )
                        )
                        .values(error_message=str(e)[:500])
                    )
                    await db.commit()
            
            return False


async def restore_running_queues():
    """
    Restore any queues that were running when the server stopped.
    Call this on application startup.
    """
    async with async_session() as db:
        result = await db.execute(
            select(EnrichmentQueue).where(
                EnrichmentQueue.status == EnrichmentQueueStatus.RUNNING
            )
        )
        running_queues = result.scalars().all()
        
        for queue in running_queues:
            logger.info(f"Restoring queue for user {queue.user_id}")
            manager = get_queue_manager(queue.user_id)
            asyncio.create_task(manager.start())
