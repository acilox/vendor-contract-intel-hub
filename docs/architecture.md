# Architecture

## Components

- **FastAPI gateway** — receives uploads via `POST /v1/documents`, persists
  the file, computes SHA-256 for dedupe, runs the pipeline inline (mock mode)
  or enqueues it via RQ (live mode).
- **PostgreSQL** — durable store for tenants, users, vendor profiles,
  documents, versions, classifications, extractions, evidence spans,
  validation results, risk scores, decisions, review tasks/actions, policy
  + schema registries, audit logs, encrypted connector accounts.
- **Redis + RQ** — queue used for asynchronous document processing in live
  mode. Phase 1 runs everything inline; the queue is wired but not on the
  critical path until Phase 3.
- **Pipeline executor** (`vci_hub.pipeline.executor`) — single function that
  orchestrates parse → classify → extract → validate → risk → policy →
  decision → review task → audit, all within one DB session.
- **Operator console** — Jinja2 + HTMX views over the same Postgres data.

## Request lifecycle

1. `POST /v1/documents` with `multipart/form-data`.
2. Ingestion route reads the bytes once, calls `process_document_bytes`.
3. Parser detects mime (PDF / DOCX / text), extracts text + per-word
   bboxes, computes SHA-256.
4. Dedupe lookup: if `(tenant_id, content_sha256)` exists, return existing
   document with `duplicate=true`.
5. Document row + immutable DocumentVersion (v1) row inserted.
6. Heuristic classifier predicts doc type. (LLM classifier swaps in for
   live mode.)
7. Extractor returns structured fields + per-field confidence + evidence
   spans. Mock extractor reads `data/fixtures/<doc_type>.json` and anchors
   evidence to real text positions from the parsed document.
8. Validation engine evaluates every `ValidationRuleSpec` on the schema.
   Each result is persisted as a `validation_results` row.
9. Composite confidence + risk score computed; `risk_scores` row inserted.
10. Policy engine evaluates the active YAML bundle's rules in priority order
    against `{doc_type, confidence, validation_passed, risk_band, fields}`.
    First match wins; if no match, the pipeline default fires.
11. `decisions` row inserted with action, confidence, risk, matched rule,
    model + prompt pins.
12. If action is `needs_review`, a `review_tasks` row is created (priority
    derived from risk band).
13. Document status is set accordingly; an `audit_logs` row is appended.
14. Caller commits the session.

## Idempotency

The unique constraint `uq_documents_tenant_sha` is the source of truth.
Concurrent uploads of the same file collapse to one document; the second
caller sees `duplicate=true` and never re-runs the pipeline.

## Multi-tenancy

Every domain table carries `tenant_id` with `ON DELETE CASCADE`. Console
queries always filter by the current user's tenant. Connector credentials
live in `connector_accounts` scoped to `(tenant_id, provider, name)`, with
the encrypted payload stored in `encrypted_payload` (Fernet) and a UI-safe
masked view available via `masked_credentials()`.

## Evidence model

Every extracted field links to one or more `evidence_spans`:

```
{
  "page": 1,
  "bbox": [x0, y0, x1, y1],
  "text": "Acme Robotics, Inc.",
  "char_start": 84,
  "char_end": 103,
  "confidence": 0.92
}
```

The mock extractor walks each field's `hints` value, finds the first
matching word run in the parsed document, and emits a real bounding box
(when the source is a PDF) or real char offsets (when the source is
plain text). Phase 2 of the plan adds a PDF.js overlay layer in the
review workbench that highlights the bbox when the field is hovered.

## Policy engine

The DSL is a Pydantic-validated YAML bundle. Rules are sorted ascending
by `priority`; the engine evaluates `when:` clauses in order and returns
the first match. Supported comparisons inside `when:` blocks:

- `gte`, `lte`, `gt`, `lt`, `eq`, `regex`
- Field-path lookups via `fields.<dotted.path>` (e.g.
  `fields.liability_cap_usd: { lt: 1000000 }`)
- Top-level scalars (`doc_type`, `validation_passed`, `risk_band`,
  `duplicate`) match by equality.

The engine never short-circuits with side effects — it returns a
`PolicyDecision` dataclass, and the pipeline is responsible for applying
the action.

## Observability

structlog is configured to emit JSON by default with merged contextvars.
The HTTP middleware binds `request_id`, `path`, `method` per request. The
pipeline binds `tenant_id`, `document_id`, `version` during execution.
Connector calls (in live mode) bind `provider`, `model`, `latency_ms`.

## Future extensions

- **Phase 2** — PDF.js viewer with bbox overlay in the review workbench.
- **Phase 3** — Real LLM extractor adapter (Anthropic / OpenAI / Ollama via
  one interface), schema-to-prompt compiler, retry on JSON parse failure,
  cost + latency tracking.
- **Phase 4** — Vendor entity matching (alias + TIN + fuzzy), cross-doc
  consistency checks ("MSA party name matches W-9 entity name"), composite
  vendor risk that decays over time.
- **Phase 5** — Policy YAML editor in console + simulate-against-N-docs
  endpoint + per-rule statistics.
- **Phase 6** — Eval harness: reviewer corrections → eval candidates →
  curated gold sets → regression diffs.
- **Phase 7** — Outbound webhook emitter feeding the RevOps Hub generic
  ingestion endpoint; email-in (IMAP); S3 / SFTP watchers.
