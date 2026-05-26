"""ORM models.

Importing this package registers every model with ``Base.metadata`` so Alembic
autogenerate sees them in a single import.
"""

from vci_hub.models.decisioning import (
    Decision,
    DecisionAction,
    ReviewAction,
    ReviewActionType,
    ReviewTask,
    ReviewTaskStatus,
    RiskScore,
    ValidationResult,
    ValidationSeverity,
)
from vci_hub.models.document import (
    Document,
    DocumentClassification,
    DocumentStatus,
    DocumentVersion,
)
from vci_hub.models.extraction import EvidenceSpan, Extraction, ExtractionStatus
from vci_hub.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from vci_hub.models.registries import (
    AuditLog,
    ConnectorAccount,
    DoctypeSchema,
    DoctypeSchemaVersion,
    PolicyDefinition,
    PolicyVersion,
)
from vci_hub.models.tenant import Tenant
from vci_hub.models.user import User, UserRole
from vci_hub.models.vendor import VendorProfile, VendorStatus

__all__ = [
    "AuditLog",
    "ConnectorAccount",
    "Decision",
    "DecisionAction",
    "Document",
    "DocumentClassification",
    "DocumentStatus",
    "DocumentVersion",
    "DoctypeSchema",
    "DoctypeSchemaVersion",
    "EvidenceSpan",
    "Extraction",
    "ExtractionStatus",
    "PolicyDefinition",
    "PolicyVersion",
    "ReviewAction",
    "ReviewActionType",
    "ReviewTask",
    "ReviewTaskStatus",
    "RiskScore",
    "Tenant",
    "TimestampMixin",
    "User",
    "UserRole",
    "UUIDPrimaryKeyMixin",
    "ValidationResult",
    "ValidationSeverity",
    "VendorProfile",
    "VendorStatus",
]
