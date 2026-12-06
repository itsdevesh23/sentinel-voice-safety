"""Real-time analytics and health aggregation backed by SQLite."""

from datetime import datetime
from sqlalchemy.orm import Session

from backend.app.models.conversation import Conversation
from backend.app.models.violation import Violation
from backend.app.schemas.batch import (
    CategoryCount,
    OverviewMetricsResponse,
    RiskDistributionItem,
    SeverityCount,
)


def compute_overview_metrics(
    db: Session,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    severity: str | None = None,
) -> OverviewMetricsResponse:
    """Compute dashboard KPIs and distributions strictly from stored records."""
    conv_q = db.query(Conversation)
    if start_date is not None:
        conv_q = conv_q.filter(Conversation.timestamp >= start_date)
    if end_date is not None:
        conv_q = conv_q.filter(Conversation.timestamp <= end_date)

    if severity:
        matching_conv_ids = (
            db.query(Violation.conversation_id)
            .filter(Violation.severity == severity, Violation.review_status != "false_positive")
            .distinct()
        )
        conv_q = conv_q.filter(Conversation.conversation_id.in_(matching_conv_ids))

    convs = conv_q.all()
    conv_ids = [c.conversation_id for c in convs]
    total_conversations = len(convs)

    if conv_ids:
        viol_q = db.query(Violation).filter(Violation.conversation_id.in_(conv_ids))
        if severity:
            viol_q = viol_q.filter(
                Violation.severity == severity, Violation.review_status != "false_positive"
            )
        violations = viol_q.all()
    else:
        violations = []

    active_conv_ids_with_violations = {
        v.conversation_id for v in violations if v.review_status != "false_positive"
    }
    conversations_with_violations = len(active_conv_ids_with_violations)
    violation_rate_pct = (
        round((conversations_with_violations / total_conversations) * 100.0, 1)
        if total_conversations > 0
        else 0.0
    )

    critical_and_high_risk_cases = sum(
        1 for c in convs if c.risk_category in {"Critical", "High Risk"}
    )

    latencies = sorted(c.processing_time_ms for c in convs)
    avg_latency = round(sum(latencies) / len(latencies), 3) if latencies else 0.0
    p95_idx = int(0.95 * (len(latencies) - 1)) if latencies else 0
    p95_latency = round(latencies[p95_idx], 3) if latencies else 0.0

    cat_counts: dict[str, int] = {
        "privacy": 0,
        "financial_safety": 0,
        "agent_behavior": 0,
        "safety_escalation": 0,
    }
    sev_counts: dict[str, int] = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    pending_count = 0
    confirmed_count = 0
    fp_count = 0

    for v in violations:
        if v.review_status != "false_positive":
            cat_counts[v.category] = cat_counts.get(v.category, 0) + 1
            sev_counts[v.severity] = sev_counts.get(v.severity, 0) + 1
        if v.review_status == "pending_review":
            pending_count += 1
        elif v.review_status == "confirmed":
            confirmed_count += 1
        elif v.review_status == "false_positive":
            fp_count += 1

    risk_counts: dict[str, int] = {
        "Safe": 0,
        "Needs Review": 0,
        "High Risk": 0,
        "Critical": 0,
    }
    for c in convs:
        risk_counts[c.risk_category] = risk_counts.get(c.risk_category, 0) + 1

    return OverviewMetricsResponse(
        total_conversations=total_conversations,
        conversations_with_violations=conversations_with_violations,
        violation_rate_pct=violation_rate_pct,
        critical_and_high_risk_cases=critical_and_high_risk_cases,
        total_violations=len(violations),
        pending_review_violations=pending_count,
        confirmed_violations=confirmed_count,
        false_positive_violations=fp_count,
        avg_processing_latency_ms=avg_latency,
        p95_processing_latency_ms=p95_latency,
        violations_by_category=[
            CategoryCount(category=k, count=v) for k, v in cat_counts.items()
        ],
        violations_by_severity=[
            SeverityCount(severity=k, count=v) for k, v in sev_counts.items()
        ],
        risk_distribution=[
            RiskDistributionItem(risk_category=k, count=v) for k, v in risk_counts.items()
        ],
    )
