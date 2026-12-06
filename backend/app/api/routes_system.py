"""System health and runtime configuration endpoints."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.database.session import get_db
from backend.app.models.conversation import Conversation
from backend.app.models.policy import PolicyRule
from backend.app.models.system_setting import SystemConfig
from backend.app.models.violation import Violation
from backend.app.schemas.batch import SystemSettingsResponse, SystemSettingsUpdateRequest
from backend.app.schemas.policy import RiskConfigSchema
from backend.app.services.audit_service import record_audit_event
from backend.app.services.ingestion import get_runtime_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Verify database connectivity and return live system counts."""
    settings = get_settings()
    db.execute(text("SELECT 1"))
    total_convs = db.query(Conversation).count()
    total_violations = db.query(Violation).count()
    enabled_policies = db.query(PolicyRule).filter(PolicyRule.enabled.is_(True)).count()
    total_policies = db.query(PolicyRule).count()

    return {
        "status": "healthy",
        "service": settings.app_name,
        "environment": settings.env,
        "policy_version": settings.policy_version,
        "database_connected": True,
        "total_conversations": total_convs,
        "total_violations": total_violations,
        "enabled_policies": enabled_policies,
        "total_policies": total_policies,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/settings", response_model=SystemSettingsResponse)
def get_system_settings(db: Session = Depends(get_db)):
    """Return runtime detector settings and risk scoring configuration."""
    settings = get_settings()
    enable_sem, sem_thresh, risk_dict = get_runtime_settings(db)
    return SystemSettingsResponse(
        enable_semantic_detector=enable_sem,
        semantic_threshold=sem_thresh,
        policy_version=settings.policy_version,
        environment=settings.env,
        database_backend="sqlite" if settings.database_url.startswith("sqlite") else "sql",
        risk_config=risk_dict or RiskConfigSchema().model_dump(),
    )


@router.put("/settings", response_model=SystemSettingsResponse)
def update_system_settings(
    payload: SystemSettingsUpdateRequest,
    db: Session = Depends(get_db),
):
    """Update runtime detector settings with audit logging."""
    settings = get_settings()
    cfg = db.get(SystemConfig, "detector_settings")
    prev = cfg.value_json if cfg else {
        "enable_semantic_detector": settings.enable_semantic_detector,
        "semantic_threshold": settings.semantic_threshold,
    }
    new_val = dict(prev)
    if payload.enable_semantic_detector is not None:
        new_val["enable_semantic_detector"] = payload.enable_semantic_detector
    if payload.semantic_threshold is not None:
        new_val["semantic_threshold"] = payload.semantic_threshold

    if cfg is None:
        cfg = SystemConfig(
            key="detector_settings",
            value_json=new_val,
            updated_at=datetime.now(timezone.utc),
        )
        db.add(cfg)
    else:
        cfg.value_json = new_val
        cfg.updated_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        entity_type="system",
        entity_id="detector_settings",
        action="settings_updated",
        actor=payload.actor,
        previous_state=prev,
        new_state=new_val,
    )
    db.commit()
    _, _, risk_dict = get_runtime_settings(db)
    return SystemSettingsResponse(
        enable_semantic_detector=bool(new_val["enable_semantic_detector"]),
        semantic_threshold=float(new_val["semantic_threshold"]),
        policy_version=settings.policy_version,
        environment=settings.env,
        database_backend="sqlite" if settings.database_url.startswith("sqlite") else "sql",
        risk_config=risk_dict or RiskConfigSchema().model_dump(),
    )
