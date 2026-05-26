# Schema authoring

A doc-type schema is a `SchemaDescriptor` declared in Python, registered
on the global `SchemaRegistry`. Bundled schemas live under
`src/vci_hub/schemas/{w9,coi,msa,invoice}.py`. Add one for your own doc
type by following the same pattern.

## Anatomy

```python
from vci_hub.schemas.base import FieldDescriptor, SchemaDescriptor, ValidationRuleSpec

MY_SCHEMA = SchemaDescriptor(
    doc_type="purchase_order",
    version=1,
    title="Purchase order",
    description="Customer-issued PO authorising a vendor to ship goods.",
    fields=(
        FieldDescriptor(
            "po_number",
            "string",
            required=True,
            description="The PO identifier.",
            extractor_hint="Look for 'PO #', 'Purchase Order Number', etc.",
        ),
        FieldDescriptor("vendor_name", "string", required=True, description="Vendor."),
        FieldDescriptor("total", "money", required=True, description="Grand total."),
        FieldDescriptor("line_items", "list[object]", required=True,
                        description="Items with description, quantity, unit_price, total."),
    ),
    rules=(
        ValidationRuleSpec(
            id="po_number_format",
            rule="regex",
            field_path="po_number",
            value=r"^[A-Z]{2,4}-\d{4,8}$",
            severity="error",
        ),
        ValidationRuleSpec(
            id="positive_total",
            rule="gte",
            field_path="total",
            value=0.01,
            severity="error",
        ),
    ),
)
```

Register it by adding two lines to `schemas/__init__.py`:

```python
from vci_hub.schemas.purchase_order import MY_SCHEMA
_BUILTIN_SCHEMAS = [W9_SCHEMA, COI_SCHEMA, MSA_SCHEMA, INVOICE_SCHEMA, MY_SCHEMA]
```

## Field types

The bundled `FieldType` literal accepts: `string`, `integer`, `number`,
`money`, `bool`, `date`, `list[string]`, `list[object]`, `object`. Dotted
paths (`address.city`) are allowed and map to nested dicts in the
extraction output.

## Validation rules

- `required` — `field_path` must be non-null and non-empty.
- `gte` / `lte` — `field_path` numeric value compared to `value`.
- `regex` — `field_path` string matches the pattern in `value`.
- `one_of` — `field_path` value is in the tuple `value`.
- `date_before` — `fields=(a, b)`; `a <= b` after parsing as YYYY-MM-DD /
  MM/DD/YYYY / DD/MM/YYYY. Either side may be a time token (`now`,
  `now+30d`, `now-7d`).
- `sum_equals` — `sum(fields) ≈ target` within `tolerance`.

Every rule has a `severity` of `info`, `warn`, or `error`. The composite
confidence formula penalises any failing rule, but only `error`-severity
failures gate the auto-approve fallback in the pipeline.

## Mock extractor fixture

Once a schema exists, ship a matching fixture at
`data/fixtures/<doc_type>.json`:

```json
{
  "fields": { ...expected extraction output... },
  "hints":  { "<field_path>": "substring to anchor evidence to" },
  "confidence": { "<field_path>": 0.95 }
}
```

The fixture is the source of truth for the mock extractor — copy a sample
document into `data/sample/`, write the expected fields, and the mock will
anchor evidence spans to real text positions in your sample.

## Versioning

`SchemaDescriptor.version` is an integer. The registry holds every version
and `resolve_schema("foo")` returns the latest; `resolve_schema("foo", 1)`
pins a specific one. The `content_hash()` is SHA-256 over the YAML
serialisation, so two semantically identical schemas hash the same.

The DB-side mirror (`doctype_schemas` + `doctype_schema_versions`) is
loaded by Phase 5's schema editor; Phase 1 reads the in-code schemas
directly.
