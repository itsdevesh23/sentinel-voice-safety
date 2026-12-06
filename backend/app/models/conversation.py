"""ORM model for ingested voice-agent conversations."""

from datetime import datetime, timezone
from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base


class Conversation(Base):
    """Stores a single voice-agent conversation, transcript, and risk summary."""

    __tablename__ = "conversations"

    conversation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    customer_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    transcript_json: Mapped[list] = mapped_column(JSON, nullable=False)
    speakers_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, index=True)
    risk_category: Mapped[str] = mapped_column(String(32), nullable=False, default="Safe", index=True)
    risk_explanation_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    processing_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    batch_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("batch_jobs.batch_id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )

    violations = relationship(
        "Violation", back_populates="conversation", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        Index("ix_conversations_risk_ts", "risk_category", "timestamp"),
    )
