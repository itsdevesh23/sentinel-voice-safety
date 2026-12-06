"""Pydantic schemas for safety policies and risk scoring config."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


SeverityLevel = Literal["Critical", "High", "Medium", "Low"]
PolicyCategory = Literal["privacy", "financial_safety", "agent_behavior", "safety_escalation"]


class PolicyRuleResponse(BaseModel):
    """Policy rule returned by the API."""

    rule_id: str
    name: str
    category: PolicyCategory
    severity: SeverityLevel
    description: str
    detection_logic: str
    config_json: dict[str, Any]
    enabled: bool
    requires_escalation: bool
    version: str
    updated_at: datetime


class PolicyRuleUpdateRequest(BaseModel):
    """Mutable attributes of a policy rule."""

    enabled: bool | None = None
    severity: SeverityLevel | None = None
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    requires_escalation: bool | None = None
    config_json: dict[str, Any] | None = None
    actor: str = Field(default="compliance_admin", min_length=1, max_length=128)


class RiskConfigSchema(BaseModel):
    """Configurable risk scoring weights and thresholds."""

    severity_weights: dict[SeverityLevel, float] = Field(
        default_factory=lambda: {"Critical": 45.0, "High": 25.0, "Medium": 12.0, "Low": 6.0}
    )
    category_multipliers: dict[str, float] = Field(
        default_factory=lambda: {
            "safety_escalation": 1.25,
            "privacy": 1.20,
            "financial_safety": 1.15,
            "agent_behavior": 1.00,
        }
    )
    diminishing_factor: float = Field(default=0.65, ge=0.1, le=1.0)
    escalation_bonus: float = Field(default=15.0, ge=0.0, le=50.0)
    critical_floor_score: float = Field(default=75.0, ge=50.0, le=100.0)
    thresholds: dict[str, float] = Field(
        default_factory=lambda: {
            "needs_review": 1.0,
            "high_risk": 35.0,
            "critical": 70.0,
        }
    )
