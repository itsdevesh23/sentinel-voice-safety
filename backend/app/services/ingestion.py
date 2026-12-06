"""Single-conversation validation, idempotency, evaluation, and persistence service."""

from datetime import datetime, timezone
import hashlib
import json
import time
import uuid
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.exceptions import ConflictError
from backend.app.models.conversation import Conversation
from backend.app.models.policy import PolicyRule
from backend.app.models.system_setting import SystemConfig
from backend.app.models.violation import Violation
from backend.app.schemas.conversation import ConversationIngestRequest
from backend.app.services.audit_service import record_audit_event
from backend.app.services.policy_engine import PolicyEngine
from backend.app.services.risk_scoring import RiskScorer, ScoredViolationInput


def compute_payload_hash(request: ConversationIngestRequest) -> str:
    """Compute canonical SHA-256 hash of conversation content for idempotency verification."""
    canonical = {
        "conversation_id": request.conversation_id,
        "agent_id": request.agent_id,
        "customer_id": request.customer_id,
        "duration_seconds": request.duration_seconds,
        "transcript": [
            {
                "turn_index": t.turn_index if t.turn_index is not None else idx,
                "speaker": t.speaker,
                "text": t.text,
            }
            for idx, t in enumerate(request.transcript)
        ],
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_runtime_settings(db: Session) -> tuple[bool, float, dict | None]:
    """Load semantic detector toggle, threshold, and risk config from DB with env fallback."""
    app_settings = get_settings()
    enable_sem = app_settings.enable_semantic_detector
    sem_thresh = app_settings.semantic_threshold

    detector_cfg = db.get(SystemConfig, "detector_settings")
    if detector_cfg and isinstance(detector_cfg.value_json, dict):
        enable_sem = bool(detector_cfg.value_json.get("enable_semantic_detector", enable_sem))
        sem_thresh = float(detector_cfg.value_json.get("semantic_threshold", sem_thresh))

    risk_cfg = db.get(SystemConfig, "risk_scoring")
    risk_dict = risk_cfg.value_json if risk_cfg and isinstance(risk_cfg.value_json, dict) else None
    return enable_sem, sem_thresh, risk_dict


def recompute_conversation_risk(db: Session, conversation: Conversation) -> Conversation:
    """Recompute risk score and category from current non-false-positive violations."""
    _, _, risk_dict = get_runtime_settings(db)
    scorer = RiskScorer(risk_dict)
    rules_map = {r.rule_id: r for r in db.query(PolicyRule).all()}

    inputs = []
    for v in conversation.violations:
        rule = rules_map.get(v.policy_id)
        inputs.append(
            ScoredViolationInput(
                policy_id=v.policy_id,
                severity=v.severity,
                category=v.category,
                requires_escalation=bool(rule.requires_escalation) if rule else False,
                review_status=v.review_status,
            )
        )

    result = scorer.score(inputs)
    conversation.risk_score = result.score
    conversation.risk_category = result.category
    conversation.risk_explanation_json = result.explanation
    return conversation


def ingest_conversation(
    db: Session,
    request: ConversationIngestRequest,
    *,
    header_idempotency_key: str | None = None,
    batch_id: str | None = None,
    commit: bool = True,
) -> tuple[Conversation, bool]:
    """
    Ingest, evaluate, and persist a conversation with strict idempotency.

    Returns (conversation, duplicate_skipped).
    """
    started = time.perf_counter()
    clean_header_key = (
        header_idempotency_key.strip()
        if header_idempotency_key and header_idempotency_key.strip()
        else None
    )
    idempotency_key = (
        clean_header_key
        or request.idempotency_key
        or f"conv:{request.conversation_id}"
    )
    payload_hash = compute_payload_hash(request)

    existing_by_key = (
        db.query(Conversation)
        .filter(Conversation.idempotency_key == idempotency_key)
        .first()
    )
    if existing_by_key is not None:
        if (
            existing_by_key.payload_hash == payload_hash
            and existing_by_key.conversation_id == request.conversation_id
        ):
            return existing_by_key, True
        raise ConflictError(
            "Idempotency key already used with a different conversation payload.",
            details={
                "idempotency_key": idempotency_key,
                "existing_conversation_id": existing_by_key.conversation_id,
            },
        )

    existing_by_id = db.get(Conversation, request.conversation_id)
    if existing_by_id is not None:
        if existing_by_id.payload_hash == payload_hash:
            return existing_by_id, True
        raise ConflictError(
            f"Conversation '{request.conversation_id}' already exists with different content.",
            details={"conversation_id": request.conversation_id},
        )

    rules = db.query(PolicyRule).all()
    rules_map = {r.rule_id: r for r in rules}
    enable_sem, sem_thresh, risk_dict = get_runtime_settings(db)

    engine = PolicyEngine(enable_semantic=enable_sem, semantic_threshold=sem_thresh)
    candidates = engine.evaluate(request, rules)

    scorer = RiskScorer(risk_dict)
    scored_inputs = []
    for c in candidates:
        rule = rules_map[c.policy_id]
        scored_inputs.append(
            ScoredViolationInput(
                policy_id=c.policy_id,
                severity=rule.severity,
                category=rule.category,
                requires_escalation=rule.requires_escalation,
                review_status="pending_review",
            )
        )
    risk_result = scorer.score(scored_inputs)

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

    normalized_turns = [
        {
            "turn_index": t.turn_index if t.turn_index is not None else idx,
            "speaker": t.speaker,
            "text": t.text,
            "start_time": t.start_time,
            "end_time": t.end_time,
        }
        for idx, t in enumerate(request.transcript)
    ]

    conv = Conversation(
        conversation_id=request.conversation_id,
        idempotency_key=idempotency_key,
        payload_hash=payload_hash,
        agent_id=request.agent_id,
        customer_id=request.customer_id,
        timestamp=request.timestamp,
        duration_seconds=request.duration_seconds,
        transcript_json=normalized_turns,
        speakers_json=[s.model_dump() for s in request.speakers],
        metadata_json=dict(request.metadata),
        risk_score=risk_result.score,
        risk_category=risk_result.category,
        risk_explanation_json=risk_result.explanation,
        policy_version=get_settings().policy_version,
        processing_time_ms=elapsed_ms,
        batch_id=batch_id,
        created_at=datetime.now(timezone.utc),
    )

    now = datetime.now(timezone.utc)
    violation_rows: list[Violation] = []
    for c in candidates:
        rule = rules_map[c.policy_id]
        violation_rows.append(
            Violation(
                violation_id=f"VIO-{uuid.uuid4().hex[:12].upper()}",
                conversation_id=request.conversation_id,
                policy_id=c.policy_id,
                category=rule.category,
                severity=rule.severity,
                evidence_excerpt=c.evidence_excerpt,
                turn_index=c.turn_index,
                speaker=c.speaker,
                char_start=c.char_start,
                char_end=c.char_end,
                explanation=c.explanation,
                detection_method=c.detection_method,
                heuristic_score=c.heuristic_score,
                review_status="pending_review",
                detected_at=now,
            )
        )

    try:
        with db.begin_nested():
            db.add(conv)
            db.flush()
            for v in violation_rows:
                db.add(v)
            record_audit_event(
                db,
                entity_type="conversation",
                entity_id=conv.conversation_id,
                action="conversation_ingested",
                actor="ingestion_pipeline",
                new_state={
                    "risk_category": conv.risk_category,
                    "risk_score": conv.risk_score,
                    "violations_detected": len(violation_rows),
                },
            )
            db.flush()
    except IntegrityError as exc:
        # Handle concurrent duplicate insertion race deterministically
        existing = (
            db.query(Conversation)
            .filter(
                (Conversation.idempotency_key == idempotency_key)
                | (Conversation.conversation_id == request.conversation_id)
            )
            .first()
        )
        if existing is not None and existing.payload_hash == payload_hash:
            return existing, True
        raise ConflictError(
            "Concurrent ingestion conflict for conversation or idempotency key.",
            details={"conversation_id": request.conversation_id, "idempotency_key": idempotency_key},
        ) from exc

    if commit:
        db.commit()
        db.refresh(conv)
    return conv, False
