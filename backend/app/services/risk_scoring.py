"""Transparent, configurable conversation risk scoring engine."""

from dataclasses import dataclass
from typing import Any, Iterable

from backend.app.schemas.policy import RiskConfigSchema


@dataclass(frozen=True)
class ScoredViolationInput:
    """Minimal violation attributes required to score conversation risk."""

    policy_id: str
    severity: str
    category: str
    requires_escalation: bool
    review_status: str = "pending_review"


@dataclass(frozen=True)
class RiskScoreResult:
    """Computed risk score, category, and transparent mathematical breakdown."""

    score: float
    category: str
    explanation: dict[str, Any]


class RiskScorer:
    """
    Computes a transparent [0, 100] risk score and category for a conversation.

    Note: The score is a deterministic compliance triage index, NOT a statistical
    probability of harm.
    """

    def __init__(self, config: RiskConfigSchema | dict[str, Any] | None = None) -> None:
        if config is None:
            self.config = RiskConfigSchema()
        elif isinstance(config, dict):
            self.config = RiskConfigSchema(**config)
        else:
            self.config = config

    def score(self, violations: Iterable[ScoredViolationInput]) -> RiskScoreResult:
        """Compute risk score and enforce safety invariants."""
        active = [v for v in violations if v.review_status != "false_positive"]
        if not active:
            return RiskScoreResult(
                score=0.0,
                category="Safe",
                explanation={
                    "formula": "sum(weight * category_mult * diminishing^rank) + escalation_bonus",
                    "active_violation_count": 0,
                    "weighted_contributions": [],
                    "escalation_bonus": 0.0,
                    "critical_floor_applied": False,
                    "raw_total": 0.0,
                    "final_score": 0.0,
                    "note": "No active (non-false-positive) violations detected.",
                },
            )

        weights = self.config.severity_weights
        multipliers = self.config.category_multipliers

        weighted_items: list[dict[str, Any]] = []
        for v in active:
            sev_w = float(weights.get(v.severity, 10.0))  # type: ignore[arg-type]
            cat_m = float(multipliers.get(v.category, 1.0))
            weighted_items.append(
                {
                    "policy_id": v.policy_id,
                    "severity": v.severity,
                    "category": v.category,
                    "base_weight": sev_w,
                    "category_multiplier": cat_m,
                    "weighted_value": round(sev_w * cat_m, 2),
                    "requires_escalation": v.requires_escalation,
                }
            )

        weighted_items.sort(key=lambda item: item["weighted_value"], reverse=True)

        accumulated = 0.0
        for rank, item in enumerate(weighted_items):
            decay = self.config.diminishing_factor ** rank
            contribution = item["weighted_value"] * decay
            item["rank"] = rank
            item["decay_factor"] = round(decay, 4)
            item["contribution"] = round(contribution, 2)
            accumulated += contribution

        needs_escalation = any(v.requires_escalation for v in active)
        esc_bonus = self.config.escalation_bonus if needs_escalation else 0.0
        raw_total = accumulated + esc_bonus
        bounded_score = min(100.0, round(raw_total, 2))

        has_critical = any(v.severity == "Critical" for v in active)
        critical_floor_applied = False
        if has_critical and bounded_score < self.config.critical_floor_score:
            bounded_score = round(self.config.critical_floor_score, 2)
            critical_floor_applied = True

        thresholds = self.config.thresholds
        if has_critical or bounded_score >= thresholds["critical"]:
            category = "Critical"
        elif bounded_score >= thresholds["high_risk"]:
            category = "High Risk"
        elif bounded_score >= thresholds["needs_review"] or len(active) > 0:
            category = "Needs Review"
        else:
            category = "Safe"

        # Invariant 4 defensive assertion: a Critical violation must never be Safe.
        if has_critical and category == "Safe":
            category = "Critical"

        return RiskScoreResult(
            score=bounded_score,
            category=category,
            explanation={
                "formula": "min(100, sum(weight * category_mult * diminishing^rank) + escalation_bonus)",
                "active_violation_count": len(active),
                "weighted_contributions": weighted_items,
                "escalation_bonus": esc_bonus,
                "critical_floor_applied": critical_floor_applied,
                "raw_total": round(raw_total, 2),
                "final_score": bounded_score,
                "thresholds": thresholds,
                "note": "Deterministic compliance risk score (not a probability of harm).",
            },
        )
