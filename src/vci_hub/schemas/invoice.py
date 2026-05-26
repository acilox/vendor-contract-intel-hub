"""Commercial invoice schema."""

from __future__ import annotations

from vci_hub.schemas.base import FieldDescriptor, SchemaDescriptor, ValidationRuleSpec

INVOICE_SCHEMA = SchemaDescriptor(
    doc_type="invoice",
    version=1,
    title="Commercial invoice",
    description="Vendor invoice with line items, taxes, and totals.",
    fields=(
        FieldDescriptor("vendor_name", "string", required=True, description="Vendor / supplier name."),
        FieldDescriptor("invoice_number", "string", required=True, description="Invoice ID."),
        FieldDescriptor("invoice_date", "date", required=True, description="Invoice issue date."),
        FieldDescriptor("due_date", "date", description="Payment due date."),
        FieldDescriptor("currency", "string", required=True, description="ISO 4217 currency code."),
        FieldDescriptor("subtotal", "money", required=True, description="Pre-tax subtotal."),
        FieldDescriptor("tax", "money", description="Total tax."),
        FieldDescriptor("total", "money", required=True, description="Grand total."),
        FieldDescriptor(
            "line_items",
            "list[object]",
            required=True,
            description="Line items with description, quantity, unit_price, total.",
        ),
    ),
    rules=(
        ValidationRuleSpec(
            id="totals_consistent",
            rule="sum_equals",
            fields=("subtotal", "tax"),
            target="total",
            tolerance=0.02,
            severity="error",
            message="subtotal + tax does not equal total (tolerance $0.02).",
        ),
        ValidationRuleSpec(
            id="due_after_invoice",
            rule="date_before",
            fields=("invoice_date", "due_date"),
            severity="warn",
            message="due_date should be on or after invoice_date.",
        ),
        ValidationRuleSpec(
            id="currency_iso",
            rule="regex",
            field_path="currency",
            value=r"^[A-Z]{3}$",
            severity="error",
            message="currency must be a 3-letter ISO 4217 code.",
        ),
    ),
)
