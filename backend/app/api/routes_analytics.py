"""Analytics, batch history, and audit log endpoints."""

from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.database.session import get_db
from backend.app.models.audit_log import AuditLog
from backend.app.models.batch_job import BatchJob
from backend.app.schemas.batch import BatchIngestResponse, BatchRecordError, OverviewMetricsResponse
from backend.app.schemas.conversation import AuditLogResponse
from backend.app.services.analytics_service import compute_overview_metrics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=OverviewMetricsResponse)
def get_overview_metrics(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    severity: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Return real-time compliance metrics computed from stored conversations and violations."""
    return compute_overview_metrics(
        db, start_date=start_date, end_date=end_date, severity=severity
    )


@router.get("/batches", response_model=list[BatchIngestResponse])
def list_batch_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """List recent batch processing runs and error summaries."""
    jobs = db.query(BatchJob).order_by(desc(BatchJob.created_at)).limit(limit).all()
    return [
        BatchIngestResponse(
            batch_id=j.batch_id,
            source=j.source,
            total_records=j.total_records,
            processed_count=j.processed_count,
            duplicate_count=j.duplicate_count,
            failed_count=j.failed_count,
            violations_found=j.violations_found,
            processing_time_ms=j.processing_time_ms,
            errors=[BatchRecordError(**e) for e in (j.errors_json or [])],
            created_at=j.created_at,
        )
        for j in jobs
    ]


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List recent immutable audit trail entries."""
    q = db.query(AuditLog)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    rows = q.order_by(desc(AuditLog.created_at)).limit(limit).all()
    return [
        AuditLogResponse(
            audit_id=r.audit_id,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            action=r.action,
            actor=r.actor,
            previous_state_json=r.previous_state_json,
            new_state_json=r.new_state_json,
            note=r.note,
            created_at=r.created_at,
        )
        for r in rows
    ]
