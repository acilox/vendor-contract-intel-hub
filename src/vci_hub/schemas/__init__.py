"""Doc-type schema registry — Pydantic models + validation descriptors."""

from vci_hub.schemas.base import (
    FieldDescriptor,
    SchemaDescriptor,
    ValidationRuleSpec,
)
from vci_hub.schemas.coi import COI_SCHEMA
from vci_hub.schemas.invoice import INVOICE_SCHEMA
from vci_hub.schemas.msa import MSA_SCHEMA
from vci_hub.schemas.registry import (
    SchemaRegistry,
    get_registry,
    list_doc_types,
    resolve_schema,
)
from vci_hub.schemas.w9 import W9_SCHEMA

# Importing the modules ensures their schemas register on the singleton.
_BUILTIN_SCHEMAS = [W9_SCHEMA, COI_SCHEMA, MSA_SCHEMA, INVOICE_SCHEMA]
for _schema in _BUILTIN_SCHEMAS:
    get_registry().register(_schema)

__all__ = [
    "FieldDescriptor",
    "SchemaDescriptor",
    "SchemaRegistry",
    "ValidationRuleSpec",
    "get_registry",
    "list_doc_types",
    "resolve_schema",
    "W9_SCHEMA",
    "COI_SCHEMA",
    "MSA_SCHEMA",
    "INVOICE_SCHEMA",
]
