# Policy DSL

Policies live in YAML files under `policies/`. Each file is one bundle.
`make db-init` loads every `*.yaml` from the directory into the DB as a
versioned `policy_versions` row; identical content is a no-op.

## Anatomy

```yaml
name: default
description: Bundle that ships with the platform.
rules:
  - id: auto_approve_w9
    description: Clean W-9 with high confidence.
    priority: 10        # lower priority numbers evaluate first
    enabled: true       # optional, default true
    when:
      doc_type: w9
      validation_passed: true
      confidence: { gte: 0.85 }
    do:
      action: auto_approve
      reason: High-confidence W-9, validation passed.
      notify: ["#vendor-ops"]
```

A bundle must have at least one rule. Rule `id`s must be alphanumeric +
`_`/`-`. Lower priority numbers evaluate first; first match wins.

## `when:` clauses

Each key is matched against the evaluation context:

| Key | Type | Semantics |
|-----|------|-----------|
| `doc_type` | scalar | equality against the predicted doc type |
| `validation_passed` | bool | true when every error-severity rule passes |
| `risk_band` | scalar | one of `low`, `medium`, `high`, `critical` |
| `duplicate` | bool | true for re-uploads of the same SHA-256 |
| `confidence` | comparison block | composite confidence in `[0, 1]` |
| `risk_score` | comparison block | accumulated risk score |
| `fields.<dotted.path>` | scalar or comparison | extracted-fields lookup |

Comparison blocks are dicts with exactly one of `gte`, `lte`, `gt`, `lt`,
`eq`, or `regex`. Numeric comparisons coerce strings; `eq` does deep
equality; `regex` matches with `re.match`.

## `do:` actions

| Action | Effect |
|--------|--------|
| `auto_approve` | Document status → `auto_approved`. No review task. |
| `needs_review` | Document status → `needs_review`. Review task created with priority derived from risk band. |
| `quarantine` | Document status → `quarantined`. No review task. |
| `hold` | Document status → `held`. No review task. |
| `reject` | Document status → `rejected`. No review task. |

Optional sub-keys on `do:`:

- `reason` — free-form string, surfaced on the decision detail page.
- `assign_to` — string (team or user), recorded on the review task.
- `notify` — list of channels/emails for Phase 7 notification dispatch.

## Examples

Hold every COI for manual review (template default):

```yaml
- id: hold_every_coi
  priority: 15
  when: { doc_type: coi }
  do: { action: needs_review, assign_to: procurement }
```

Block MSAs with a liability cap below the procurement floor:

```yaml
- id: msa_low_cap
  priority: 20
  when:
    doc_type: msa
    fields.liability_cap_usd: { lt: 1000000 }
  do:
    action: needs_review
    reason: Liability cap below $1M floor — legal must approve.
    assign_to: legal
```

Quarantine anything below the review threshold:

```yaml
- id: quarantine_low_conf
  priority: 90
  when:
    confidence: { lt: 0.5 }
  do: { action: quarantine, reason: Composite confidence below 0.5. }
```

## Simulating

The CLI ships a `simulate-policy` command for previewing rule matches
against synthetic contexts:

```
vci simulate-policy policies/default.yaml --doc-type msa --confidence 0.7
```

Phase 5 adds an in-console editor + "simulate against last N documents"
preview before promoting a new bundle.
