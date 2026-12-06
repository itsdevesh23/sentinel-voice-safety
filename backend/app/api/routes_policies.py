"""Policy rule management and configurable risk scoring endpoints."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.exceptions import NotFoundError
from backend.app.database.session import get_db
from backend.app.models.policy import PolicyRule
from backend.app.models.system_setting import SystemConfig
from backend.app.schemas.policy import (
    PolicyRuleResponse,
    PolicyRuleUpdateRequest,
    RiskConfigSchema,
)
from backend.app.services.audit_service import record_audit_event

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("/risk-config", response_model=RiskConfigSchema)
def get_risk_config(db: Session = Depends(get_db)):
    """Get current configurable risk scoring formula weights and thresholds."""
    cfg = db.get(SystemConfig, "risk_scoring")
    if cfg and isinstance(cfg.value_json, dict):
        return RiskConfigSchema(**cfg.value_json)
    return RiskConfigSchema()


@router.put("/risk-config", response_model=RiskConfigSchema)
def update_risk_config(payload: RiskConfigSchema, db: Session = Depends(get_db)):
    """Update configurable risk scoring weights and thresholds with audit logging."""
    cfg = db.get(SystemConfig, "risk_scoring")
    prev = cfg.value_json if cfg else None
    new_val = payload.model_dump()

    if cfg is None:
        cfg = SystemConfig(
            key="risk_scoring",
            value_json=new_val,
            updated_at=datetime.now(timezone.utc),
        )
        db.add(cfg)
    else:
        cfg.value_json = new_val
        cfg.updated_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        entity_type="policy",
        entity_id="risk_scoring",
        action="risk_config_updated",
        actor="compliance_admin",
        previous_state=prev,
        new_state=new_val,
    )
    db.commit()
    return payload


@router.get("", response_model=list[PolicyRuleResponse])
def list_policies(db: Session = Depends(get_db)):
    """List all configured safety policy rules."""
    rules = db.query(PolicyRule).order_by(PolicyRule.rule_id).all()
    return [
        PolicyRuleResponse(
            rule_id=r.rule_id,
            name=r.name,
            category=r.category,  # type: ignore[arg-type]
            severity=r.severity,  # type: ignore[arg-type]
            description=r.description,
            detection_logic=r.detection_logic,
            config_json=r.config_json or {},
            enabled=r.enabled,
            requires_escalation=r.requires_escalation,
            version=r.version,
            updated_at=r.updated_at,
        )
        for r in rules
    ]


@router.patch("/{rule_id}", response_model=PolicyRuleResponse)
def update_policy(
    rule_id: str,
    payload: PolicyRuleUpdateRequest,
    db: Session = Depends(get_db),
):
    """Enable/disable a rule or update its severity/description/config."""
    rule = db.get(PolicyRule, rule_id)
    if rule is None:
        raise NotFoundError("PolicyRule", rule_id)

    prev_state = {
        "enabled": rule.enabled,
        "severity": rule.severity,
        "requires_escalation": rule.requires_escalation,
        "config_json": rule.config_json,
    }

    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.description is not None:
        rule.description = payload.description
    if payload.requires_escalation is not None:
        rule.requires_escalation = payload.requires_escalation
    if payload.config_json is not None:
        rule.config_json = payload.config_json
    rule.updated_at = datetime.now(timezone.utc)

    new_state = {
        "enabled": rule.enabled,
        "severity": rule.severity,
        "requires_escalation": rule.requires_escalation,
        "config_json": rule.config_json,
    }
    action = "policy_toggled" if payload.enabled is not None else "policy_updated"
    record_audit_event(
        db,
        entity_type="policy",
        entity_id=rule.rule_id,
        action=action,
        actor=payload.actor,
        previous_state=prev_state,
        new_state=new_state,
    )

    db.commit()
    db.refresh(rule)
    return PolicyRuleResponse(
        rule_id=rule.rule_id,
        name=rule.name,
        category=rule.category,  # type: ignore[arg-type]
        severity=rule.severity,  # type: ignore[arg-type]
        description=rule.description,
        detection_logic=rule.detection_logic,
        config_json=rule.config_json or {},
        enabled=rule.enabled,
        requires_escalation=rule.requires_escalation,
        version=rule.version,
        updated_at=rule.updated_at,
    )
