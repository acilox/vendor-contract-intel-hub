"""Structured extractions + per-field evidence spans."""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vci_hub.db.base import Base
from vci_hub.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ExtractionStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Extraction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured output for a (document_version, schema_version) pair."""

    __tablename__ = "extractions"

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    schema_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="mock", nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(120))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[ExtractionStatus] = mapped_column(
        SAEnum(ExtractionStatus, name="extraction_status"),
        default=ExtractionStatus.PENDING,
        nullable=False,
        index=True,
    )
    fields: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    field_confidence: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    completeness: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    average_field_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[float | None] = mapped_column(Float)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)

    evidence_spans: Mapped[list[EvidenceSpan]] = relationship(
        back_populates="extraction",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Extraction {self.schema_name}#{self.schema_version} {self.status}>"


class EvidenceSpan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per extracted field — links the value back to its source coordinates."""

    __tablename__ = "evidence_spans"

    extraction_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("extractions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_path: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    page: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list[float] | None] = mapped_column(JSONB)
    text_snippet: Mapped[str | None] = mapped_column(Text)
    char_start: Mapped[int | None] = mapped_column(Integer)
    char_end: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    extraction: Mapped[Extraction] = relationship(back_populates="evidence_spans")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<EvidenceSpan {self.field_path} p{self.page}>"
