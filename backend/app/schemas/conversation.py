"""Pydantic schemas for conversation ingestion and inspection."""

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class TranscriptTurn(BaseModel):
    """Single conversational turn with speaker attribution."""

    turn_index: int | None = Field(default=None, ge=0)
    speaker: str = Field(..., min_length=1, max_length=64)
    text: str = Field(..., max_length=20000)
    start_time: float | None = Field(default=None, ge=0.0)
    end_time: float | None = Field(default=None, ge=0.0)

    @field_validator("speaker")
    @classmethod
    def normalize_speaker(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not cleaned:
            raise ValueError("speaker cannot be blank")
        if cleaned in {"ai", "bot", "assistant", "voice_agent", "rep"}:
            return "agent"
        if cleaned in {"user", "caller", "client", "borrower"}:
            return "customer"
        return cleaned


class SpeakerInfo(BaseModel):
    """Metadata describing a participant in the voice call."""

    role: str = Field(..., min_length=1, max_length=64)
    speaker_id: str = Field(..., min_length=1, max_length=128)
    label: str | None = Field(default=None, max_length=128)


class ConversationIngestRequest(BaseModel):
    """Input payload for ingesting a single voice-agent conversation."""

    conversation_id: str = Field(..., min_length=1, max_length=128)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=160)
    agent_id: str = Field(..., min_length=1, max_length=128)
    customer_id: str = Field(..., min_length=1, max_length=128)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_seconds: float = Field(default=0.0, ge=0.0, le=86400.0)
    transcript: list[TranscriptTurn] = Field(default_factory=list)
    speakers: list[SpeakerInfo] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("conversation_id", "agent_id", "customer_id")
    @classmethod
    def strip_non_empty(cls, v: str, info) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("identifier cannot be blank")
        if info.field_name == "conversation_id" and ("/" in cleaned or "\\" in cleaned):
            raise ValueError("conversation_id cannot contain path separators")
        return cleaned

    @field_validator("idempotency_key")
    @classmethod
    def strip_idempotency_key(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("idempotency_key cannot be blank")
        return cleaned

    @field_validator("timestamp")
    @classmethod
    def ensure_utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc)


class ViolationSummary(BaseModel):
    """Compact violation summary embedded in conversation responses."""

    violation_id: str
    conversation_id: str
    policy_id: str
    policy_name: str | None = None
    category: str
    severity: Literal["Critical", "High", "Medium", "Low"]
    evidence_excerpt: str
    turn_index: int | None = None
    speaker: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    explanation: str
    detection_method: str
    heuristic_score: float | None = None
    review_status: str
    reviewer_notes: str | None = None
    detected_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None


class AuditLogResponse(BaseModel):
    """Audit trail entry."""

    audit_id: str
    entity_type: str
    entity_id: str
    action: str
    actor: str
    previous_state_json: dict[str, Any] | None = None
    new_state_json: dict[str, Any] | None = None
    note: str | None = None
    created_at: datetime


class ConversationResponse(BaseModel):
    """Summary representation of a processed conversation."""

    conversation_id: str
    idempotency_key: str
    agent_id: str
    customer_id: str
    timestamp: datetime
    duration_seconds: float
    turn_count: int
    violation_count: int
    risk_score: float
    risk_category: Literal["Safe", "Needs Review", "High Risk", "Critical"]
    policy_version: str
    processing_time_ms: float
    metadata: dict[str, Any]
    created_at: datetime
    duplicate_skipped: bool = False


class ConversationDetailResponse(ConversationResponse):
    """Full investigation payload with transcript, violations, and audit history."""

    transcript: list[TranscriptTurn]
    speakers: list[SpeakerInfo]
    risk_explanation: dict[str, Any]
    violations: list[ViolationSummary]
    audit_history: list[AuditLogResponse]


class ConversationListResponse(BaseModel):
    """Paginated conversation list."""

    items: list[ConversationResponse]
    total: int
    page: int
    page_size: int
