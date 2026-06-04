"""Policy + schema registries, audit log, encrypted connector accounts."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vci_hub.db.base import Base
from vci_hub.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from vci_hub.models.tenant import Tenant
from vci_hub.security.encryption import decrypt_value, encrypt_value, mask_secret


# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------
class PolicyDefinition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "policy_definitions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_policies_tenant_name"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)

    tenant: Mapped[Tenant] = relationship(Tenant)
    versions: Mapped[list[PolicyVersion]] = relationship(
        back_populates="definition",
        cascade="all, delete-orphan",
        order_by="PolicyVersion.version_number.desc()",
    )


class PolicyVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("definition_id", "version_number", name="uq_policy_versions_def_ver"),
    )

    definition_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("policy_definitions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    yaml_source: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_rules: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    is_current: Mapped[bool] = mapped_column(default=True, nullable=False)

    definition: Mapped[PolicyDefinition] = relationship(back_populates="versions")


# ---------------------------------------------------------------------------
# Doc-type schemas (DB-side registry mirroring the in-code Pydantic schemas)
# ---------------------------------------------------------------------------
class DoctypeSchema(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "doctype_schemas"
    __table_args__ = (
        UniqueConstraint("tenant_id", "doc_type", name="uq_doctype_schemas_tenant_type"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)

    versions: Mapped[list[DoctypeSchemaVersion]] = relationship(
        back_populates="definition",
        cascade="all, delete-orphan",
        order_by="DoctypeSchemaVersion.version_number.desc()",
    )


class DoctypeSchemaVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "doctype_schema_versions"
    __table_args__ = (
        UniqueConstraint("definition_id", "version_number", name="uq_doctype_schema_versions_def_ver"),
    )

    definition_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("doctype_schemas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    yaml_source: Mapped[str] = mapped_column(Text, nullable=False)
    field_descriptors: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    validation_rules: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)
    is_current: Mapped[bool] = mapped_column(default=True, nullable=False)

    definition: Mapped[DoctypeSchema] = relationship(back_populates="versions")


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------
class AuditLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "audit_logs"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(120))
    summary: Mapped[str | None] = mapped_column(Text)
    before_state: Mapped[dict | None] = mapped_column(JSONB)
    after_state: Mapped[dict | None] = mapped_column(JSONB)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, nullable=False)


# ---------------------------------------------------------------------------
# Connector accounts (encrypted)
# ---------------------------------------------------------------------------
class ConnectorAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "connector_accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "provider", "name", name="uq_connector_accounts_tenant_provider_name"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    encrypted_payload: Mapped[str] = mapped_column(Text, nullable=False)
    public_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)

    tenant: Mapped[Tenant] = relationship(Tenant)

    def set_credentials(self, payload: dict) -> None:
        self.encrypted_payload = encrypt_value(json.dumps(payload, sort_keys=True))

    def get_credentials(self) -> dict:
        if not self.encrypted_payload:
            return {}
        return json.loads(decrypt_value(self.encrypted_payload))

    def masked_credentials(self) -> dict:
        return {k: mask_secret(str(v)) for k, v in self.get_credentials().items()}
