# vendor-contract-intel-hub

[![CI](https://github.com/acilox/vendor-contract-intel-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/acilox/vendor-contract-intel-hub/actions/workflows/ci.yml)

A self-hosted Python platform that turns vendor and contract documents into
**structured, evidenced, risk-scored decisions** — with a policy engine, a
human-in-the-loop review queue, an immutable audit trail, and an operator
console.

This is the first project in the **AI Tooling & Automations** portfolio
category. It is intentionally not "another PDF-to-JSON extractor": the focus
is the production-grade pattern enterprises actually pay for in 2026 —
extraction + evidence + validation + risk + policy + review + audit, in
one transaction.

## Problem domain

Every B2B company onboarding a vendor hits the same pile of unstructured
documents: W-9s, certificates of insurance, SOC 2 reports, MSAs, NDAs,
invoices, POs. Today that work is done manually in spreadsheets or with
$100K+/yr SaaS tools (Vendr, Ironclad, ContractPodAi). The cost of doing it
badly is real: expired COIs slipping into procurement, MSAs auto-renewing
with liability caps below the policy floor, invoices paid against wrong
rates, vendor risk scored only after something has gone wrong.

This repo is a reference implementation of the production-grade patterns:

- **Schema-driven extraction.** Per-doc-type Pydantic schemas with field
  descriptors + extractor hints. Bundled types: W-9, COI, MSA, Invoice.
- **Evidence-first.** Every extracted field links to one or more
  `evidence_spans` with page, bounding box, source snippet, and char offsets.
  The mock extractor anchors evidence to *real* word positions from the
  parsed document — bboxes are not synthetic.
- **Composite confidence.** Per-document score combining completeness,
  validation pass rate, and average field confidence.
- **Layered validation.** Required, regex, gte/lte, one_of, date_before,
  sum_equals — including time tokens like `now+30d`.
- **Risk scoring.** Per-document risk score and band derived from
  validation failures, completeness, and confidence; rolls up to a per-vendor
  risk score (Phase 4 extends this further).
- **Policy DSL.** YAML bundles with priority-ordered first-match-wins rules,
  `when:` blocks with comparisons + field-path lookups, and a `do:` action
  (`auto_approve`, `needs_review`, `quarantine`, `hold`, `reject`).
- **Operator console.** Jinja2 + HTMX UI: dashboard, documents, doc detail
  (with evidence table), vendors, review queue + approve/reject, quarantine,
  policies, schemas, connectors, audit log, upload.
- **Mock-first.** Bundled deterministic extractors with fixture-anchored
  outputs. The platform runs end-to-end with `CONNECTOR_MODE=mock` (default) and
  zero real API keys.
- **Audit-ready.** Append-only `audit_logs` table records every state
  transition with actor, action, summary, and metadata.

## Architecture

```mermaid
flowchart LR
  A[Inbound document<br/>upload / email / S3] --> B[FastAPI ingestion]
  B --> C[Parse: PyMuPDF / DOCX / text<br/>+ SHA-256 dedupe]
  C --> D[(PostgreSQL<br/>documents + versions)]
  D --> E[Classify<br/>heuristic / LLM]
  E --> F[Extract<br/>mock fixture / LLM]
  F --> G[Validate<br/>required / gte / regex / sum_equals]
  G --> H[Risk score<br/>composite confidence + factors]
  H --> I[Policy engine<br/>first-match-wins YAML]
  I -->|auto_approve| J[Finalised]
  I -->|needs_review| K[Review queue]
  I -->|quarantine| L[Quarantine + reason]
  K --> M[Operator workbench<br/>fields + evidence + approve/reject]
  M --> N[Audit log]
```

## Layout

```
src/vci_hub/
  config/        pydantic-settings + structlog setup
  db/            SQLAlchemy 2.0 base, engine, session_scope
  security/      Fernet credential cipher, bcrypt + SHA-256 passwords
  models/        tenants, users, vendor_profiles, documents,
                 document_versions, document_classifications, extractions,
                 evidence_spans, validation_results, risk_scores, decisions,
                 review_tasks, review_actions, policy_definitions/versions,
                 doctype_schemas/versions, audit_logs, connector_accounts
  parsing/       PyMuPDF PDF parser (text + bbox), DOCX, plain-text, SHA-256
  classifiers/   Heuristic keyword classifier (W-9 / COI / MSA / Invoice)
  schemas/       Pluggable registry: W-9, COI, MSA, Invoice schemas
                 (Pydantic field descriptors + validation rule specs)
  extraction/    Extractor ABC + MockExtractor (fixture-anchored evidence)
                 + LLM provider stub (Phase 3 wires Anthropic/OpenAI/Ollama)
  validation/    Rule engine: required, gte/lte, regex, one_of,
                 date_before (with now+/-Nd tokens), sum_equals
  risk/          Composite confidence + per-document risk score + band
  policy/        Pydantic-validated YAML DSL + first-match-wins engine
                 + YAML loader that upserts policy versions into the DB
  pipeline/      End-to-end executor: parse → classify → extract → validate
                 → risk → policy → decision → review task → audit
  queue/         Redis + RQ client + process_document_job
  api/           FastAPI app, auth, ingestion, console routes, Jinja2 + HTMX,
                 dark CSS
  cli/           Typer CLI: serve, worker, db-init, demo, demo-ingest,
                 list-schemas, list-policies, simulate-policy

policies/         Default YAML policy bundle (auto-approve W9/invoice,
                  hold expiring COI, route low-cap MSA to legal)
doctype_schemas/  (reserved for tenant-specific overrides)
data/sample/      W-9, COI, MSA, Invoice sample documents (text)
data/fixtures/    Mock-extractor JSON fixtures with evidence hints
alembic/          Migration environment + baseline schema (every table + ENUM)
tests/
  unit/           parser, classifier, schemas, validation, risk, policy,
                  mock extractor, password, encryption (42 tests)
  integration/    end-to-end pipeline against Postgres (skip without
                  VCI_TEST_POSTGRES_URL)
```

## Stack

- Python 3.11+
- FastAPI · Uvicorn · Jinja2 · HTMX
- SQLAlchemy 2.0 · Alembic · PostgreSQL 16 (pgvector image)
- Redis 7 · RQ
- PyMuPDF · pdfplumber · python-docx · Pillow
- pydantic 2 · pydantic-settings · structlog
- cryptography (Fernet) · bcrypt
- httpx · tenacity · PyYAML
- Typer · Rich
- pytest · ruff · black · mypy

## Quickstart

### 1) Run the dependencies

```
docker compose up -d postgres redis
```

### 2) Install + seed

```
cp .env.example .env
make install
```

The defaults in `.env.example` keep `CONNECTOR_MODE=mock` and every API
key as `__PLACEHOLDER__`. The full pipeline (parse → decide) runs without
any real keys.

### 3) Seed demo data + ingest every sample

```
make demo
```

This creates the demo tenant + admin, loads `policies/default.yaml`, and
runs each sample document end-to-end. The terminal prints one line per
doc showing classification + confidence + decision + matched policy rule.

### 4) Explore the operator console

```
make serve
```

Open `http://localhost:8000` and sign in with the credentials printed by
`make demo`. The dashboard shows KPIs and recent runs; the **Documents**
list links into the detail view with extraction fields, evidence spans,
validation results, risk factors, decision, and (when applicable) the
approve/reject review actions.

### 5) Send a document via the API

```
curl -X POST -F file=@data/sample/msa_acme.txt http://localhost:8000/v1/documents
```

Returns the document id, status, classification, decision, confidence,
risk band, and the policy rule that matched.

## Demo outcomes (mock mode, zero credentials)

The `make demo` command runs every sample fixture through the platform and
prints something like:

```
w9_acme.txt       — classified=w9 (100%)     conf=98%  risk=low  decision=auto_approve   (auto_approve_w9)
coi_acme.txt      — classified=coi (88%)     conf=88%  risk=low  decision=needs_review   (hold_expiring_coi)
msa_acme.txt      — classified=msa (78%)     conf=97%  risk=low  decision=needs_review   (msa_low_liability_cap, $500K < $1M floor)
invoice_acme.txt  — classified=invoice (88%) conf=99%  risk=low  decision=auto_approve   (auto_approve_invoice, totals balance)
```

Every value above (including bounding boxes when run against a real PDF)
is derived from real text positions in the bundled sample documents —
nothing is synthetic.

## CLI

```
vci --help
vci db-init                 # create tables + seed demo tenant + load policies
vci demo                    # db-init + ingest every sample
vci demo-ingest data/sample/msa_acme.txt
vci list-schemas            # all registered doc-type schemas
vci list-policies           # policy bundles in the DB
vci simulate-policy policies/default.yaml --doc-type msa --confidence 0.95
vci serve                   # FastAPI app
vci worker                  # RQ worker
```

## Going live

1. Set `CONNECTOR_MODE=live` and `LLM_PROVIDER=anthropic` (or `openai` /
   `ollama`) in `.env`.
2. Set the corresponding API key (`ANTHROPIC_API_KEY=...`, etc).
3. Replace `FERNET_KEY` with a real key:
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
4. Phase 3 of the plan wires the real LLM extractor. The `MockExtractor` is
   the active default until then.

## Tests

```
make test                                          # 42 unit tests
VCI_TEST_POSTGRES_URL=postgresql+psycopg2://vci:vci@localhost:5433/vci_hub_test make test
```

Unit tests cover parsing, the classifier, every doc-type schema, the
validation engine (including `sum_equals` and time tokens), risk scoring,
the policy DSL + engine, the mock extractor with bundled fixtures, Fernet
encryption, and bcrypt passwords. Integration tests cover the full
document → decision pipeline against Postgres.

## Design notes

- **Sync SQLAlchemy on purpose.** The worker pool is RQ (sync). Sharing
  the ORM between FastAPI handlers and workers without an async/sync
  boundary keeps the model code consistent.
- **Pipeline is one transaction.** Parse → classify → extract → validate
  → risk → policy → decision → review task → audit all happen inside the
  caller's session, with `session.commit()` at the very end. Failures
  rollback the entire chain.
- **Dedupe is the DB.** The unique constraint on
  `(tenant_id, content_sha256)` is the source of truth for idempotency;
  duplicate uploads collapse to the existing document.
- **Evidence is non-negotiable.** Every extracted value links to where it
  came from. This is what makes the platform "audit-ready" in the 2026
  governance sense (KPMG, Rasa). Most existing OSS IDP projects skip it.
- **Mock-first.** Every demo, every screenshot, every test runs without
  any real LLM or SaaS credentials. The fixture-driven mock extractor is
  *deterministic* and uses real text positions from the bundled samples,
  so the demo is faithful to the live behaviour.

## About this code

Open-source companion to the document-intelligence and operator-tooling work
done by [acilox](https://github.com/acilox). Designed to complement the
[`revenue-ops-automation-hub`](https://github.com/acilox/revenue-ops-automation-hub)
repo: VCI Hub emits `vendor.*` and `document.*` webhooks into RevOps Hub's
generic ingestion endpoint to drive the multi-system response (CRM update,
Slack notify, email).
