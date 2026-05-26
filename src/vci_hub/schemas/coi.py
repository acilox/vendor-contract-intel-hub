"""Certificate of Insurance schema."""

from __future__ import annotations

from vci_hub.schemas.base import FieldDescriptor, SchemaDescriptor, ValidationRuleSpec

COI_SCHEMA = SchemaDescriptor(
    doc_type="coi",
    version=1,
    title="Certificate of Insurance (ACORD 25)",
    description="Standard certificate evidencing insurance coverage for a named insured.",
    fields=(
        FieldDescriptor("carrier", "string", required=True, description="Insurance carrier name."),
        FieldDescriptor(
            "policy_number",
            "string",
            required=True,
            description="Policy / certificate number.",
        ),
        FieldDescriptor(
            "policy_type",
            "string",
            description="commercial_general_liability | umbrella | workers_comp | professional_liability | cyber.",
        ),
        FieldDescriptor("named_insured", "string", description="Name on the policy."),
        FieldDescriptor("effective_date", "date", required=True, description="Coverage start date."),
        FieldDescriptor("expiry_date", "date", required=True, description="Coverage end date."),
        FieldDescriptor(
            "coverage_limits_usd.each_occurrence",
            "money",
            description="Per-occurrence coverage limit in USD.",
        ),
        FieldDescriptor(
            "coverage_limits_usd.aggregate",
            "money",
            description="Aggregate coverage limit in USD.",
        ),
        FieldDescriptor(
            "additional_insureds",
            "list[string]",
            description="Any additional insured parties listed.",
        ),
    ),
    rules=(
        ValidationRuleSpec(
            id="policy_dates_sane",
            rule="date_before",
            fields=("effective_date", "expiry_date"),
            severity="error",
            message="effective_date must be before expiry_date.",
        ),
        ValidationRuleSpec(
            id="expiring_within_30d",
            rule="date_before",
            fields=("expiry_date", "now+30d"),
            severity="warn",
            message="Policy expires within 30 days — refresh required.",
        ),
        ValidationRuleSpec(
            id="min_coverage_each_occurrence",
            rule="gte",
            field_path="coverage_limits_usd.each_occurrence",
            value=1_000_000,
            severity="warn",
            message="Each-occurrence limit below the $1M policy floor.",
        ),
    ),
)
