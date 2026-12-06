"""Violation querying and auditable reviewer workflow endpoints."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.core.exceptions import NotFoundError, SentinelError
from backend.app.database.session import get_db
from backend.app.models.audit_log import AuditLog
from backend.app.models.conversation import Conversation
from backend.app.models.policy import PolicyRule
from backend.app.models.violation import Violation
from backend.app.schemas.conversation import AuditLogResponse
from backend.app.schemas.violation import (
    ViolationDetailResponse,
    ViolationListResponse,
    ViolationReviewRequest,
)
from backend.app.services.audit_service import record_audit_event
from backend.app.services.ingestion import recompute_conversation_risk

router = APIRouter(prefix="/violations", tags=["violations"])


def _to_violation_detail(
    v: Violation,
    rules_map: dict[str, str],
    conv: Conversation | None,
    audit_entries: list[AuditLog],
) -> ViolationDetailResponse:
    return ViolationDetailResponse(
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
        agent_id=conv.agent_id if conv else None,
        customer_id=conv.customer_id if conv else None,
        conversation_risk_category=conv.risk_category if conv else None,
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


@router.get("", response_model=ViolationListResponse)
def list_violations(
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    policy_id: str | None = Query(default=None),
    conversation_id: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List violations with severity, category, status, and date filters."""
    q = db.query(Violation)
    if severity:
        q = q.filter(Violation.severity == severity)
    if category:
        q = q.filter(Violation.category == category)
    if review_status:
        q = q.filter(Violation.review_status == review_status)
    if policy_id:
        q = q.filter(Violation.policy_id == policy_id)
    if conversation_id:
        q = q.filter(Violation.conversation_id == conversation_id)
    if start_date:
        q = q.filter(Violation.detected_at >= start_date)
    if end_date:
        q = q.filter(Violation.detected_at <= end_date)

    total = q.count()
    rows = (
        q.order_by(desc(Violation.detected_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    rules_map = {r.rule_id: r.name for r in db.query(PolicyRule).all()}
    conv_ids = {r.conversation_id for r in rows}
    convs = {
        c.conversation_id: c
        for c in db.query(Conversation).filter(Conversation.conversation_id.in_(conv_ids or {"__none__"})).all()
    }

    return ViolationListResponse(
        items=[
            _to_violation_detail(r, rules_map, convs.get(r.conversation_id), [])
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{violation_id}", response_model=ViolationDetailResponse)
def get_violation(violation_id: str, db: Session = Depends(get_db)):
    """Get a single violation and its reviewer audit log."""
    v = db.get(Violation, violation_id)
    if v is None:
        raise NotFoundError("Violation", violation_id)
    rules_map = {r.rule_id: r.name for r in db.query(PolicyRule).all()}
    conv = db.get(Conversation, v.conversation_id)
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.entity_type == "violation", AuditLog.entity_id == violation_id)
        .order_by(desc(AuditLog.created_at))
        .all()
    )
    return _to_violation_detail(v, rules_map, conv, audits)


@router.patch("/{violation_id}/review", response_model=ViolationDetailResponse)
def review_violation(
    violation_id: str,
    payload: ViolationReviewRequest,
    db: Session = Depends(get_db),
):
    """Confirm, mark false positive, resolve, or annotate a violation with full audit logging."""
    v = db.get(Violation, violation_id)
    if v is None:
        raise NotFoundError("Violation", violation_id)
    if payload.review_status is None and payload.reviewer_notes is None:
        raise SentinelError(
            "Provide at least one of 'review_status' or 'reviewer_notes'.",
            code="empty_review_update",
        )

    conv = db.get(Conversation, v.conversation_id)
    if conv is None:
        raise NotFoundError("Conversation", v.conversation_id)

    prev_state = {
        "review_status": v.review_status,
        "reviewer_notes": v.reviewer_notes,
        "conversation_risk_score": conv.risk_score,
        "conversation_risk_category": conv.risk_category,
    }

    if payload.review_status is not None:
        v.review_status = payload.review_status
    if payload.reviewer_notes is not None:
        v.reviewer_notes = payload.reviewer_notes

    v.reviewed_at = datetime.now(timezone.utc)
    v.reviewed_by = payload.reviewer_id

    db.flush()
    db.refresh(conv)
    recompute_conversation_risk(db, conv)

    new_state = {
        "review_status": v.review_status,
        "reviewer_notes": v.reviewer_notes,
        "conversation_risk_score": conv.risk_score,
        "conversation_risk_category": conv.risk_category,
    }

    action = "status_changed" if payload.review_status is not None else "note_added"
    record_audit_event(
        db,
        entity_type="violation",
        entity_id=v.violation_id,
        action=action,
        actor=payload.reviewer_id,
        previous_state=prev_state,
        new_state=new_state,
        note=payload.reviewer_notes,
    )

    db.commit()
    db.refresh(v)

    rules_map = {r.rule_id: r.name for r in db.query(PolicyRule).all()}
    audits = (
        db.query(AuditLog)
        .filter(AuditLog.entity_type == "violation", AuditLog.entity_id == violation_id)
        .order_by(desc(AuditLog.created_at))
        .all()
    )
    return _to_violation_detail(v, rules_map, conv, audits)
