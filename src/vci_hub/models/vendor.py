"""Vendor profile — logical entity over time across many documents."""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vci_hub.db.base import Base
from vci_hub.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from vci_hub.models.tenant import Tenant


class VendorStatus(str, enum.Enum):
    PROSPECT = "prospect"
    ONBOARDING = "onboarding"
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    SUSPENDED = "suspended"
    OFFBOARDED = "offboarded"


class VendorProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Logical vendor entity. Documents link to this for risk + history rollups."""

    __tablename__ = "vendor_profiles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "tin", name="uq_vendor_profiles_tenant_tin"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    aliases: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    tin: Mapped[str | None] = mapped_column(String(32), index=True)
    country: Mapped[str | None] = mapped_column(String(2))
    status: Mapped[VendorStatus] = mapped_column(
        SAEnum(VendorStatus, name="vendor_status"), default=VendorStatus.PROSPECT, nullable=False, index=True
    )
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    risk_band: Mapped[str | None] = mapped_column(String(10))  # low | medium | high | critical
    owner_email: Mapped[str | None] = mapped_column(String(320))
    notes: Mapped[str | None] = mapped_column(Text)

    tenant: Mapped[Tenant] = relationship(Tenant)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<VendorProfile {self.legal_name}>"
