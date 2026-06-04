"""Validation, risk scoring, decision, and human-review records."""

from __future__ import annotations

import datetime as _dt
import enum
import uuid

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vci_hub.db.base import Base
from vci_hub.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
class ValidationSeverity(str, enum.Enum):
    INFO = "info"
    WARN = "warn"
    ERROR = "error"


class ValidationResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "validation_results"

    extraction_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("extractions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(String(120), nullable=False)
    field_path: Mapped[str | None] = mapped_column(String(255))
    passed: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    severity: Mapped[ValidationSeverity] = mapped_column(
        SAEnum(ValidationSeverity, name="validation_severity"),
        default=ValidationSeverity.ERROR,
        nullable=False,
    )
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# Risk
# ---------------------------------------------------------------------------
class RiskScore(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "risk_scores"

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    band: Mapped[str] = mapped_column(String(10), default="low", nullable=False, index=True)
    factors: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)


# ---------------------------------------------------------------------------
# Decisions
# ---------------------------------------------------------------------------
class DecisionAction(str, enum.Enum):
    AUTO_APPROVE = "auto_approve"
    NEEDS_REVIEW = "needs_review"
    QUARANTINE = "quarantine"
    HOLD = "hold"
    REJECT = "reject"


class Decision(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "decisions"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action: Mapped[DecisionAction] = mapped_column(
        SAEnum(DecisionAction, name="decision_action"), nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    risk_band: Mapped[str] = mapped_column(String(10), default="low", nullable=False)
    matched_policy_id: Mapped[str | None] = mapped_column(String(120), index=True)
    policy_version_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    model_provider: Mapped[str | None] = mapped_column(String(40))
    model_name: Mapped[str | None] = mapped_column(String(120))
    reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# Human review queue
# ---------------------------------------------------------------------------
class ReviewTaskStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT_BACK = "sent_back"


class ReviewActionType(str, enum.Enum):
    ASSIGN = "assign"
    EDIT_FIELD = "edit_field"
    APPROVE = "approve"
    REJECT = "reject"
    SEND_BACK = "send_back"
    COMMENT = "comment"


class ReviewTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "review_tasks"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[ReviewTaskStatus] = mapped_column(
        SAEnum(ReviewTaskStatus, name="review_task_status"),
        default=ReviewTaskStatus.OPEN,
        nullable=False,
        index=True,
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    priority: Mapped[int] = mapped_column(Integer, default=5, nullable=False, index=True)
    due_at: Mapped[_dt.datetime | None] = mapped_column()
    reason: Mapped[str | None] = mapped_column(Text)

    actions: Mapped[list[ReviewAction]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="ReviewAction.created_at",
    )


class ReviewAction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "review_actions"

    task_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("review_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    actor_email: Mapped[str | None] = mapped_column(String(320))
    action_type: Mapped[ReviewActionType] = mapped_column(
        SAEnum(ReviewActionType, name="review_action_type"), nullable=False, index=True
    )
    field_path: Mapped[str | None] = mapped_column(String(255))
    before_value: Mapped[dict | None] = mapped_column(JSONB)
    after_value: Mapped[dict | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)

    task: Mapped[ReviewTask] = relationship(back_populates="actions")
