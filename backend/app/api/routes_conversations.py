"""Conversation ingestion, batch upload, and investigation API routes."""

from datetime import datetime
import json
from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.core.exceptions import NotFoundError, SentinelError
from backend.app.database.session import get_db
from backend.app.models.audit_log import AuditLog
from backend.app.models.conversation import Conversation
from backend.app.models.policy import PolicyRule
from backend.app.models.violation import Violation
from backend.app.schemas.batch import BatchIngestRequest, BatchIngestResponse, BatchRecordError
from backend.app.schemas.conversation import (
    AuditLogResponse,
    ConversationDetailResponse,
    ConversationIngestRequest,
    ConversationListResponse,
    ConversationResponse,
    SpeakerInfo,
    TranscriptTurn,
    ViolationSummary,
)
from backend.app.services.batch_processor import parse_csv_conversations, process_batch
from backend.app.services.ingestion import ingest_conversation
from backend.app.services.sample_loader import load_sample_dataset

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _to_conversation_summary(conv: Conversation, duplicate_skipped: bool = False) -> ConversationResponse:
    return ConversationResponse(
        conversation_id=conv.conversation_id,
        idempotency_key=conv.idempotency_key,
        agent_id=conv.agent_id,
        customer_id=conv.customer_id,
        timestamp=conv.timestamp,
        duration_seconds=conv.duration_seconds,
        turn_count=len(conv.transcript_json or []),
        violation_count=len([v for v in conv.violations if v.review_status != "false_positive"]),
        risk_score=conv.risk_score,
        risk_category=conv.risk_category,  # type: ignore[arg-type]
        policy_version=conv.policy_version,
        processing_time_ms=conv.processing_time_ms,
        metadata=conv.metadata_json or {},
        created_at=conv.created_at,
        duplicate_skipped=duplicate_skipped,
    )


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationIngestRequest,
    response: Response,
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
    db: Session = Depends(get_db),
):
    """Ingest and evaluate a single voice-agent conversation."""
    conv, duplicate_skipped = ingest_conversation(
        db, payload, header_idempotency_key=x_idempotency_key
    )
    if duplicate_skipped:
        response.status_code = status.HTTP_200_OK
    return _to_conversation_summary(conv, duplicate_skipped=duplicate_skipped)


@router.post("/batch", response_model=BatchIngestResponse, status_code=status.HTTP_200_OK)
def ingest_batch(payload: BatchIngestRequest, db: Session = Depends(get_db)):
    """Process a batch of conversations with per-record fault isolation."""
    batch = process_batch(db, payload.conversations, source=payload.source)
    return BatchIngestResponse(
        batch_id=batch.batch_id,
        source=batch.source,
        total_records=batch.total_records,
        processed_count=batch.processed_count,
        duplicate_count=batch.duplicate_count,
        failed_count=batch.failed_count,
        violations_found=batch.violations_found,
        processing_time_ms=batch.processing_time_ms,
        errors=[BatchRecordError(**err) for err in (batch.errors_json or [])],
        created_at=batch.created_at,
    )


@router.post("/upload", response_model=BatchIngestResponse, status_code=status.HTTP_200_OK)
async def upload_conversations_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload a JSON or CSV file containing conversation records."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise SentinelError("Uploaded file is empty.", code="empty_file")

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SentinelError("Uploaded file must be UTF-8 encoded.", code="invalid_encoding") from exc

    filename = (file.filename or "").lower()
    if filename.endswith(".csv"):
        records = parse_csv_conversations(text)
        source = "csv_upload"
    else:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SentinelError(f"Invalid JSON upload: {exc}", code="invalid_json") from exc
        if isinstance(parsed, list):
            records = parsed
        elif isinstance(parsed, dict) and isinstance(parsed.get("conversations"), list):
            records = parsed["conversations"]
        else:
            raise SentinelError(
                "JSON upload must be a list of conversations or an object with a 'conversations' array.",
                code="invalid_json_structure",
            )
        source = "json_upload"

    if not records:
        raise SentinelError("No conversation records found in uploaded file.", code="empty_batch")

    batch = process_batch(db, records, source=source)
    return BatchIngestResponse(
        batch_id=batch.batch_id,
        source=batch.source,
        total_records=batch.total_records,
        processed_count=batch.processed_count,
        duplicate_count=batch.duplicate_count,
        failed_count=batch.failed_count,
        violations_found=batch.violations_found,
        processing_time_ms=batch.processing_time_ms,
        errors=[BatchRecordError(**err) for err in (batch.errors_json or [])],
        created_at=batch.created_at,
    )


@router.post("/seed-sample", status_code=status.HTTP_200_OK)
def seed_sample_conversations(db: Session = Depends(get_db)):
    """Load the built-in synthetic sample dataset (idempotent for existing IDs)."""
    result = load_sample_dataset(db, only_if_empty=False)
    if result is None:
        raise NotFoundError("Sample dataset", "data/sample_conversations.json")
    return result


@router.get("", response_model=ConversationListResponse)
def list_conversations(
    risk_category: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    flagged_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List processed conversations with pagination and compliance filters."""
    q = db.query(Conversation)
    if risk_category:
        q = q.filter(Conversation.risk_category == risk_category)
    if agent_id:
        q = q.filter(Conversation.agent_id == agent_id)
    if start_date:
        q = q.filter(Conversation.timestamp >= start_date)
    if end_date:
        q = q.filter(Conversation.timestamp <= end_date)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(
            (Conversation.conversation_id.ilike(pattern))
            | (Conversation.agent_id.ilike(pattern))
            | (Conversation.customer_id.ilike(pattern))
        )
    if severity:
        conv_ids = (
            db.query(Violation.conversation_id)
            .filter(Violation.severity == severity, Violation.review_status != "false_positive")
            .distinct()
        )
        q = q.filter(Conversation.conversation_id.in_(conv_ids))
    if flagged_only:
        flagged_ids = (
            db.query(Violation.conversation_id)
            .filter(Violation.review_status != "false_positive")
            .distinct()
        )
        q = q.filter(Conversation.conversation_id.in_(flagged_ids))

    total = q.count()
    items = (
        q.order_by(desc(Conversation.timestamp), desc(Conversation.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ConversationListResponse(
        items=[_to_conversation_summary(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_detail(conversation_id: str, db: Session = Depends(get_db)):
    """Retrieve complete investigation view for a conversation."""
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation", conversation_id)

    rules_map = {r.rule_id: r.name for r in db.query(PolicyRule).all()}
    violation_ids = [v.violation_id for v in conv.violations]

    audit_q = db.query(AuditLog).filter(
        ((AuditLog.entity_type == "conversation") & (AuditLog.entity_id == conversation_id))
        | ((AuditLog.entity_type == "violation") & (AuditLog.entity_id.in_(violation_ids or ["__none__"])))
    )
    audit_entries = audit_q.order_by(desc(AuditLog.created_at)).all()

    return ConversationDetailResponse(
        conversation_id=conv.conversation_id,
        idempotency_key=conv.idempotency_key,
        agent_id=conv.agent_id,
        customer_id=conv.customer_id,
        timestamp=conv.timestamp,
        duration_seconds=conv.duration_seconds,
        turn_count=len(conv.transcript_json or []),
        violation_count=len([v for v in conv.violations if v.review_status != "false_positive"]),
        risk_score=conv.risk_score,
        risk_category=conv.risk_category,  # type: ignore[arg-type]
        policy_version=conv.policy_version,
        processing_time_ms=conv.processing_time_ms,
        metadata=conv.metadata_json or {},
        created_at=conv.created_at,
        duplicate_skipped=False,
        transcript=[TranscriptTurn(**t) for t in (conv.transcript_json or [])],
        speakers=[SpeakerInfo(**s) for s in (conv.speakers_json or [])],
        risk_explanation=conv.risk_explanation_json or {},
        violations=[
            ViolationSummary(
                violation_id=v.violation_id,
                conversation_id=v.conversation_id,
                policy_id=v.policy_id,
                policy_name=rules_map.get(v.policy_id),
                category=v.category,
                severity=v.severity,  # type: ignore[arg-type]
                evidence_excerpt=v.evidence_excerpt,
                turn_index=v.turn_index,
                speaker=v.speaker,
                char_start=v.char_start,
                char_end=v.char_end,
                explanation=v.explanation,
                detection_method=v.detection_method,
                heuristic_score=v.heuristic_score,
                review_status=v.review_status,
                reviewer_notes=v.reviewer_notes,
                detected_at=v.detected_at,
                reviewed_at=v.reviewed_at,
                reviewed_by=v.reviewed_by,
            )
            for v in conv.violations
        ],
        audit_history=[
            AuditLogResponse(
                audit_id=a.audit_id,
                entity_type=a.entity_type,
                entity_id=a.entity_id,
                action=a.action,
                actor=a.actor,
                previous_state_json=a.previous_state_json,
                new_state_json=a.new_state_json,
                note=a.note,
                created_at=a.created_at,
            )
            for a in audit_entries
        ],
    )
