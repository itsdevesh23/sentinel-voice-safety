"""Database initialization, default policy seeding, and synthetic sample loader."""

from datetime import datetime, timezone
import json
from pathlib import Path
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.conversation import Conversation
from backend.app.models.policy import PolicyRule
from backend.app.models.system_setting import SystemConfig
from backend.app.policies.definitions import DEFAULT_POLICIES
from backend.app.schemas.policy import RiskConfigSchema
from backend.app.services.batch_processor import process_batch

ROOT_DIR = Path(__file__).resolve().parents[3]
SAMPLE_JSON_PATH = ROOT_DIR / "data" / "sample_conversations.json"


def seed_default_policies_and_config(db: Session) -> None:
    """Ensure all default policies and system configs exist in the database."""
    now = datetime.now(timezone.utc)
    for item in DEFAULT_POLICIES:
        existing = db.get(PolicyRule, item["rule_id"])
        if existing is None:
            db.add(PolicyRule(**item, updated_at=now))

    if db.get(SystemConfig, "risk_scoring") is None:
        db.add(
            SystemConfig(
                key="risk_scoring",
                value_json=RiskConfigSchema().model_dump(),
                updated_at=now,
            )
        )

    if db.get(SystemConfig, "detector_settings") is None:
        settings = get_settings()
        db.add(
            SystemConfig(
                key="detector_settings",
                value_json={
                    "enable_semantic_detector": settings.enable_semantic_detector,
                    "semantic_threshold": settings.semantic_threshold,
                },
                updated_at=now,
            )
        )

    db.commit()


def load_sample_dataset(db: Session, *, only_if_empty: bool = True) -> dict | None:
    """Load synthetic sample conversations from data/sample_conversations.json."""
    if only_if_empty and db.query(Conversation).count() > 0:
        return None
    if not SAMPLE_JSON_PATH.exists():
        return None

    with SAMPLE_JSON_PATH.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    records = payload if isinstance(payload, list) else payload.get("conversations", [])
    for rec in records:
        if isinstance(rec, dict):
            meta = dict(rec.get("metadata") or {})
            meta["is_sample"] = True
            rec["metadata"] = meta

    batch = process_batch(db, records, source="sample_seed")
    return {
        "batch_id": batch.batch_id,
        "total_records": batch.total_records,
        "processed_count": batch.processed_count,
        "duplicate_count": batch.duplicate_count,
        "failed_count": batch.failed_count,
        "violations_found": batch.violations_found,
    }
