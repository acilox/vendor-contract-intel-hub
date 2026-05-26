"""US Form W-9 schema."""

from __future__ import annotations

from vci_hub.schemas.base import FieldDescriptor, SchemaDescriptor, ValidationRuleSpec

W9_SCHEMA = SchemaDescriptor(
    doc_type="w9",
    version=1,
    title="US Form W-9",
    description="Request for Taxpayer Identification Number and Certification.",
    fields=(
        FieldDescriptor(
            "legal_name",
            "string",
            required=True,
            description="Name as shown on income tax return (Box 1).",
            extractor_hint="The legal name in Box 1, exactly as written.",
        ),
        FieldDescriptor(
            "business_name",
            "string",
            description="DBA / trade name (Box 2).",
        ),
        FieldDescriptor(
            "entity_type",
            "string",
            required=True,
            description="Federal tax classification: individual, c_corp, s_corp, partnership, trust, llc.",
            extractor_hint="Map the box checked in section 3 to one of the listed values.",
        ),
        FieldDescriptor(
            "tin",
            "string",
            required=True,
            description="EIN (XX-XXXXXXX) or SSN (XXX-XX-XXXX).",
            extractor_hint="Extract digits with original separators.",
        ),
        FieldDescriptor("address.street", "string", description="Street address."),
        FieldDescriptor("address.city", "string", description="City."),
        FieldDescriptor("address.state", "string", description="State / province."),
        FieldDescriptor("address.postal_code", "string", description="ZIP / postal code."),
        FieldDescriptor("signature_date", "date", description="Signature date."),
    ),
    rules=(
        ValidationRuleSpec(
            id="tin_format",
            rule="regex",
            field_path="tin",
            value=r"^(\d{3}-\d{2}-\d{4}|\d{2}-\d{7})$",
            severity="error",
            message="TIN must be SSN (XXX-XX-XXXX) or EIN (XX-XXXXXXX).",
        ),
        ValidationRuleSpec(
            id="entity_type_known",
            rule="one_of",
            field_path="entity_type",
            value=("individual", "c_corp", "s_corp", "partnership", "trust", "llc"),
            severity="error",
        ),
        ValidationRuleSpec(
            id="legal_name_present",
            rule="required",
            field_path="legal_name",
            severity="error",
        ),
    ),
)
