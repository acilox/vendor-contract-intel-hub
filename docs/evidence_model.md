# Evidence model

Every extracted field links to one or more `evidence_spans`. This is the
single most important design decision in the repo: it is what makes the
platform "audit-ready" in the 2026 governance sense (KPMG, Rasa).

## Schema

```
evidence_spans
  id              UUID
  extraction_id   UUID  → extractions.id
  field_path      str   ("legal_name", "address.city", "line_items[0].total")
  page            int   (1-indexed) — null for plain-text sources
  bbox            JSONB ([x0, y0, x1, y1]) — null for non-spatial sources
  text_snippet    text  the actual source text
  char_start      int   absolute char offset into the document text
  char_end        int   absolute char offset into the document text
  confidence      float in [0, 1]
```

## Where it comes from

The mock extractor reads each field's `hint` from
`data/fixtures/<doc_type>.json` and anchors it to the first matching word
run in the parsed document. PDFs produce real bounding boxes via
PyMuPDF's `get_text("words")`; plain-text sources produce char offsets
only. Either way, the evidence is *not synthetic* — it points at a real
position in the source bytes.

Live LLM extractors (Phase 3) will be required to return the same
shape — JSON with per-field `evidence` arrays. The schema-to-prompt
compiler emits an explicit "include source bbox or char range for each
extracted field" instruction so the model's output can be validated +
anchored.

## Where it goes

- **Document detail page** lists every extracted field next to its
  evidence span (page, bbox, snippet, confidence). When the field is
  hovered, Phase 2's PDF.js overlay layer will highlight the bbox.
- **Audit log** can reference the evidence span ID when recording a
  manual correction.
- **Eval harness** (Phase 6) treats evidence as part of the gold-set
  answer — a regression that returns the right value with the wrong
  bbox is still a regression.

## Reviewer corrections

When a reviewer edits a field via the workbench, the system stores a
`review_actions` row with `before_value` and `after_value`. Phase 2 will
also allow drawing a new bbox to re-anchor the evidence span — the
edited span becomes the canonical evidence going forward, and the
original span is kept for audit.
