"""Master Service Agreement schema."""

from __future__ import annotations

from vci_hub.schemas.base import FieldDescriptor, SchemaDescriptor, ValidationRuleSpec

MSA_SCHEMA = SchemaDescriptor(
    doc_type="msa",
    version=1,
    title="Master Service Agreement",
    description="Top-level commercial agreement between a customer and a vendor.",
    fields=(
        FieldDescriptor(
            "parties",
            "list[object]",
            required=True,
            description="Named parties to the agreement (legal name + role).",
            extractor_hint='Return a list like [{"name": "...", "role": "customer|vendor"}].',
        ),
        FieldDescriptor("effective_date", "date", required=True, description="Effective date."),
        FieldDescriptor("term_months", "integer", description="Initial term in months."),
        FieldDescriptor(
            "auto_renewal",
            "bool",
            required=True,
            description="Whether the contract auto-renews at term end.",
        ),
        FieldDescriptor(
            "payment_net_days",
            "integer",
            description="Net payment days (e.g. 30, 45, 60).",
        ),
        FieldDescriptor(
            "liability_cap_usd",
            "money",
            description="Aggregate limitation of liability cap in USD.",
        ),
        FieldDescriptor(
            "indemnification",
            "string",
            description="One-line summary of the indemnification clause.",
        ),
        FieldDescriptor(
            "governing_law",
            "string",
            description="Governing law jurisdiction (e.g. 'Delaware').",
        ),
        FieldDescriptor(
            "termination_for_convenience_days",
            "integer",
            description="Notice period (in days) required for termination for convenience.",
        ),
    ),
    rules=(
        ValidationRuleSpec(
            id="parties_at_least_two",
            rule="required",
            field_path="parties",
            severity="error",
            message="MSA must list at least two parties.",
        ),
        ValidationRuleSpec(
            id="liability_floor",
            rule="gte",
            field_path="liability_cap_usd",
            value=250_000,
            severity="warn",
            message="Liability cap is below the $250K floor.",
        ),
        ValidationRuleSpec(
            id="payment_terms_reasonable",
            rule="lte",
            field_path="payment_net_days",
            value=90,
            severity="warn",
            message="Payment terms exceed Net-90.",
        ),
    ),
)
