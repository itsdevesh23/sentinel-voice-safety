"""Pydantic schemas for batch ingestion, analytics, and settings."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class BatchIngestRequest(BaseModel):
    """Batch ingestion JSON payload accepting raw dicts so malformed items fail per-record."""

    conversations: list[Any] = Field(..., min_length=1, max_length=5000)
    source: str = Field(default="api", max_length=32)


class BatchRecordError(BaseModel):
    """Per-record validation or processing failure."""

    index: int
    conversation_id: str | None = None
    error: str


class BatchIngestResponse(BaseModel):
    """Summary returned after processing a batch."""

    batch_id: str
    source: str
    total_records: int
    processed_count: int
    duplicate_count: int
    failed_count: int
    violations_found: int
    processing_time_ms: float
    errors: list[BatchRecordError] = Field(default_factory=list)
    created_at: datetime


class CategoryCount(BaseModel):
    category: str
    count: int


class RiskDistributionItem(BaseModel):
    risk_category: str
    count: int


class SeverityCount(BaseModel):
    severity: str
    count: int


class OverviewMetricsResponse(BaseModel):
    """Real-time aggregated compliance metrics."""

    total_conversations: int
    conversations_with_violations: int
    violation_rate_pct: float
    critical_and_high_risk_cases: int
    total_violations: int
    pending_review_violations: int
    confirmed_violations: int
    false_positive_violations: int
    avg_processing_latency_ms: float
    p95_processing_latency_ms: float
    violations_by_category: list[CategoryCount]
    violations_by_severity: list[SeverityCount]
    risk_distribution: list[RiskDistributionItem]


class SystemSettingsResponse(BaseModel):
    """System-wide settings returned to the Settings page."""

    enable_semantic_detector: bool
    semantic_threshold: float
    policy_version: str
    environment: str
    database_backend: str
    risk_config: dict[str, Any]


class SystemSettingsUpdateRequest(BaseModel):
    """Mutable runtime settings."""

    enable_semantic_detector: bool | None = None
    semantic_threshold: float | None = Field(default=None, ge=0.1, le=0.99)
    actor: str = Field(default="system_admin", min_length=1, max_length=128)
