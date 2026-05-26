# Troubleshooting

## `connection refused` on `make db-init`

Postgres isn't up yet or the host/port in `.env` doesn't match what's
bound on your machine.

```
docker compose up -d postgres
psql -h localhost -p 5433 -U vci -d vci_hub -c "select 1"
```

## `Invalid Fernet token` on startup

You changed `FERNET_KEY` after seeding encrypted credentials. Either
revert the key, or re-create the affected `connector_accounts` rows with
their plaintext credentials and call `set_credentials({...})` again under
the new key.

For demos, leaving `FERNET_KEY=__PLACEHOLDER__` is fine — a deterministic
fallback key is derived from `SESSION_SECRET`. Don't do this in
production.

## Pipeline returns `QUARANTINED` with "No fixture found"

The mock extractor couldn't find a matching JSON file in
`DOC_FIXTURE_DIR`. Either:

1. Add a fixture: `data/fixtures/<doc_type>.json` (canonical) or
   `data/fixtures/<doc_type>__<first-8-chars-of-sha>.json` (per-doc).
2. Flip to live mode: set `CONNECTOR_MODE=live` and `LLM_PROVIDER=anthropic`
   (or openai/ollama) plus the matching API key.

## Classifier returns the wrong doc type

The heuristic classifier uses keyword counts. If your document is genuinely
mixed (e.g. an invoice that happens to mention "Master Service Agreement"),
declare the doc type at upload time:

```bash
curl -X POST -F file=@x.pdf -F declared_doc_type=invoice http://localhost:8000/v1/documents
```

Phase 3 swaps in an LLM-backed classifier with full document context.

## Policy didn't match what I expected

Use the CLI simulator to inspect:

```
vci simulate-policy policies/default.yaml \
    --doc-type msa --confidence 0.95 --risk-band low
```

Remember that priority numbers are *ascending* (lower = higher priority)
and the engine returns the first match. If your catch-all rule is firing
when a specific rule should, the specific rule's `when:` block is too
strict.

## Tests skip integration with "Set VCI_TEST_POSTGRES_URL ..."

By design. Integration tests use PG-specific types (JSONB, ENUMs). Provide
a URL:

```
psql -h localhost -p 5433 -U vci -c "create database vci_hub_test"
export VCI_TEST_POSTGRES_URL=postgresql+psycopg2://vci:vci@localhost:5433/vci_hub_test
make test
```

Unit tests (42 of them) don't require any external services and run by
default.

## Worker isn't picking up documents

Phase 1 of the plan runs the pipeline inline on upload. The Redis +
RQ queue plumbing is wired (`vci worker`) but not on the critical path
until Phase 3 (real LLMs) — at that point the API ingest endpoint will
enqueue the heavy lifting instead of doing it synchronously.
