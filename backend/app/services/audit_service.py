"""Append-only audit logging service."""

from datetime import datetime, timezone
from typing import Any
import uuid
from sqlalchemy.orm import Session

from backend.app.models.audit_log import AuditLog


def record_audit_event(
    db: Session,
    *,
    entity_type: str,
    entity_id: str,
    action: str,
    actor: str,
    previous_state: dict[str, Any] | None = None,
    new_state: dict[str, Any] | None = None,
    note: str | None = None,
) -> AuditLog:
    """Create an immutable audit log entry in the current database session."""
    entry = AuditLog(
        audit_id=f"AUD-{uuid.uuid4().hex[:12].upper()}",
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor=actor,
        previous_state_json=previous_state,
        new_state_json=new_state,
        note=note,
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    return entry
