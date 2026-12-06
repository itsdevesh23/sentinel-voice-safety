"""Pydantic schemas for violation listing and reviewer workflow."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

from backend.app.schemas.conversation import AuditLogResponse, ViolationSummary


ReviewStatus = Literal["pending_review", "confirmed", "false_positive", "resolved"]


class ViolationReviewRequest(BaseModel):
    """Payload for reviewing/updating a violation."""

    review_status: ReviewStatus | None = None
    reviewer_notes: str | None = Field(default=None, max_length=4000)
    reviewer_id: str = Field(default="reviewer_1", min_length=1, max_length=128)


class ViolationDetailResponse(ViolationSummary):
    """Violation plus its audit log and conversation metadata."""

    agent_id: str | None = None
    customer_id: str | None = None
    conversation_risk_category: str | None = None
    audit_history: list[AuditLogResponse] = Field(default_factory=list)


class ViolationListResponse(BaseModel):
    """Paginated violation list."""

    items: list[ViolationDetailResponse]
    total: int
    page: int
    page_size: int
