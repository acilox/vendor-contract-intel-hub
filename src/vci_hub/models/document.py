"""Documents, immutable versions, and classifications."""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vci_hub.db.base import Base
from vci_hub.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from vci_hub.models.tenant import Tenant
from vci_hub.models.vendor import VendorProfile


class DocumentStatus(str, enum.Enum):
    RECEIVED = "received"
    PARSED = "parsed"
    CLASSIFIED = "classified"
    EXTRACTED = "extracted"
    VALIDATED = "validated"
    DECIDED = "decided"
    AUTO_APPROVED = "auto_approved"
    NEEDS_REVIEW = "needs_review"
    QUARANTINED = "quarantined"
    HELD = "held"
    REJECTED = "rejected"
    FINALIZED = "finalized"


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A single inbound document. Content-addressed by SHA-256 for dedupe."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "content_sha256", name="uq_documents_tenant_sha"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("vendor_profiles.id", ondelete="SET NULL"),
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    source_channel: Mapped[str] = mapped_column(String(40), default="upload", nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        SAEnum(DocumentStatus, name="document_status"),
        default=DocumentStatus.RECEIVED,
        nullable=False,
        index=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text)

    tenant: Mapped[Tenant] = relationship(Tenant)
    vendor: Mapped[VendorProfile | None] = relationship(VendorProfile)
    versions: Mapped[list[DocumentVersion]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentVersion.version_number.desc()",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Document {self.original_filename} {self.status}>"


class DocumentVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Each re-parse / re-extraction is a new immutable version with version pins."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_doc_versions_doc_ver"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_version: Mapped[str] = mapped_column(String(40), default="v1", nullable=False)
    classifier_version: Mapped[str] = mapped_column(String(40), default="v1", nullable=False)
    extractor_version: Mapped[str] = mapped_column(String(40), default="v1", nullable=False)
    schema_version_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    policy_version_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    model_provider: Mapped[str | None] = mapped_column(String(40))
    model_name: Mapped[str | None] = mapped_column(String(120))
    raw_text: Mapped[str | None] = mapped_column(Text)
    page_texts: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    is_current: Mapped[bool] = mapped_column(default=True, nullable=False)

    document: Mapped[Document] = relationship(back_populates="versions")
    classifications: Mapped[list[DocumentClassification]] = relationship(
        back_populates="document_version",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<DocumentVersion {self.document_id}#{self.version_number}>"


class DocumentClassification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Predicted document type with confidence + ranked alternatives."""

    __tablename__ = "document_classifications"

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    alternatives: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)
    classifier: Mapped[str] = mapped_column(String(64), default="heuristic", nullable=False)

    document_version: Mapped[DocumentVersion] = relationship(back_populates="classifications")
