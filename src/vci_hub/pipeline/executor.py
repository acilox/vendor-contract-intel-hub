"""End-to-end pipeline executor.

Designed to run inline (from CLI/tests) and from an RQ worker (Phase 3).
Each invocation either creates a new Document or returns the existing one
(idempotent by content_sha256). All side-effects happen within the caller's
session; the executor never commits — callers do.
"""

from __future__ import annotations

import datetime as _dt
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vci_hub.classifiers import HeuristicClassifier
from vci_hub.config import get_logger, get_settings
from vci_hub.extraction import ExtractorError, get_extractor
from vci_hub.models import (
    AuditLog,
    Decision,
    DecisionAction,
    Document,
    DocumentClassification,
    DocumentStatus,
    DocumentVersion,
    EvidenceSpan,
    Extraction,
    ExtractionStatus,
    PolicyDefinition,
    PolicyVersion,
    ReviewTask,
    ReviewTaskStatus,
    RiskScore,
    Tenant,
    ValidationResult,
    ValidationSeverity,
)
from vci_hub.parsing import ParsedDocument, parse_bytes
from vci_hub.policy import PolicyBundle, PolicyEngine, parse_policy_bundle
from vci_hub.risk import compute_composite_confidence, score_document
from vci_hub.schemas import resolve_schema
from vci_hub.schemas.registry import SchemaNotFoundError
from vci_hub.validation import evaluate_rules

_log = get_logger("pipeline")


# ---------------------------------------------------------------------------
# Input + output
# ---------------------------------------------------------------------------
@dataclass
class IngestRequest:
    tenant: Tenant
    filename: str
    content: bytes
    source_channel: str = "upload"
    declared_doc_type: str | None = None


@dataclass
class PipelineOutcome:
    document: Document
    document_version: DocumentVersion | None = None
    classification: DocumentClassification | None = None
    extraction: Extraction | None = None
    decision: Decision | None = None
    review_task: ReviewTask | None = None
    risk: RiskScore | None = None
    duplicate: bool = False
    error: str | None = None
    matched_policy_id: str | None = None
    extracted_fields: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------
def process_document_bytes(session: Session, request: IngestRequest) -> PipelineOutcome:
    settings = get_settings()
    storage_dir = Path(settings.doc_storage_dir)
    storage_dir.mkdir(parents=True, exist_ok=True)

    parsed = parse_bytes(request.content, filename=request.filename)
    existing = session.scalar(
        select(Document).where(
            Document.tenant_id == request.tenant.id,
            Document.content_sha256 == parsed.sha256,
        )
    )
    if existing is not None:
        _log.info("ingest_duplicate", sha=parsed.sha256, document_id=str(existing.id))
        return PipelineOutcome(document=existing, duplicate=True)

    storage_path = storage_dir / f"{parsed.sha256}__{request.filename}"
    storage_path.write_bytes(request.content)

    document = Document(
        tenant_id=request.tenant.id,
        original_filename=request.filename,
        mime_type=parsed.mime_type,
        content_sha256=parsed.sha256,
        byte_size=parsed.byte_size,
        page_count=parsed.page_count,
        storage_path=str(storage_path),
        source_channel=request.source_channel,
        status=DocumentStatus.PARSED,
    )
    session.add(document)
    session.flush()

    return process_document_record(
        session, document, parsed=parsed, declared_doc_type=request.declared_doc_type
    )


def process_document_record(
    session: Session,
    document: Document,
    *,
    parsed: ParsedDocument | None = None,
    declared_doc_type: str | None = None,
) -> PipelineOutcome:
    """Run the rest of the pipeline against an already-persisted Document."""

    if parsed is None:
        storage_path = Path(document.storage_path)
        if not storage_path.exists():
            raise FileNotFoundError(f"Document storage path missing: {storage_path}")
        parsed = parse_bytes(storage_path.read_bytes(), filename=document.original_filename)

    outcome = PipelineOutcome(document=document)
    version = _create_version(session, document, parsed)
    outcome.document_version = version

    # ---- Classification ----
    classification = _classify(session, version, parsed, declared_doc_type)
    outcome.classification = classification
    document.status = DocumentStatus.CLASSIFIED
    session.flush()

    if classification is None or classification.confidence <= 0.0:
        document.status = DocumentStatus.QUARANTINED
        document.error_message = "Could not classify document"
        outcome.error = "Could not classify document"
        _audit(
            session,
            document.tenant_id,
            action="document.quarantined",
            target=document,
            summary="Classifier produced no candidate above 0.0 confidence.",
        )
        return outcome

    # ---- Extraction ----
    try:
        extraction = _extract(session, version, classification.doc_type, parsed)
    except ExtractorError as exc:
        document.status = DocumentStatus.QUARANTINED
        document.error_message = str(exc)
        outcome.error = str(exc)
        _audit(
            session,
            document.tenant_id,
            action="document.quarantined",
            target=document,
            summary=f"Extractor failure: {exc}",
        )
        return outcome
    outcome.extraction = extraction
    outcome.extracted_fields = extraction.fields
    document.status = DocumentStatus.EXTRACTED
    session.flush()

    # ---- Validation ----
    try:
        schema = resolve_schema(classification.doc_type)
    except SchemaNotFoundError:
        schema = None
    rule_results = evaluate_rules(schema, extraction.fields) if schema else []
    for r in rule_results:
        session.add(
            ValidationResult(
                extraction_id=extraction.id,
                rule_id=r.rule_id,
                field_path=r.field_path,
                passed=r.passed,
                severity=ValidationSeverity(r.severity),
                message=r.message,
                details=r.details,
            )
        )
    document.status = DocumentStatus.VALIDATED
    session.flush()

    # ---- Composite confidence + risk ----
    fake_result = _to_extractionresult_shape(extraction)
    composite = compute_composite_confidence(fake_result, rule_results)
    risk = score_document(fake_result, rule_results)
    risk_row = RiskScore(
        document_version_id=version.id,
        score=risk.score,
        band=risk.band,
        factors=list(risk.factors),
    )
    session.add(risk_row)
    outcome.risk = risk_row

    # ---- Policy + decision ----
    bundle = _load_active_policy_bundle(session, document.tenant_id)
    context = {
        "doc_type": classification.doc_type,
        "confidence": composite.composite,
        "validation_passed": all(r.passed for r in rule_results if r.severity == "error"),
        "risk_score": risk.score,
        "risk_band": risk.band,
        "duplicate": False,
        "fields": extraction.fields,
    }

    decision_outcome = bundle.evaluate(context) if bundle is not None else None
    settings = get_settings()
    if decision_outcome is None:
        if composite.composite >= settings.pipeline_auto_approve_threshold and all(
            r.passed or r.severity != "error" for r in rule_results
        ):
            action = DecisionAction.AUTO_APPROVE
            reason = "Default: confidence above auto-approve threshold with no error-severity validation failures."
        elif composite.composite < settings.pipeline_review_threshold:
            action = DecisionAction.QUARANTINE
            reason = "Default: confidence below review threshold."
        else:
            action = DecisionAction(settings.pipeline_default_decision)
            reason = "Default: no policy matched, fell through to default decision."
        matched_id = None
        assign_to = None
    else:
        action = DecisionAction(decision_outcome.action)
        reason = decision_outcome.reason
        matched_id = decision_outcome.matched_rule_id
        assign_to = decision_outcome.assign_to

    decision = Decision(
        tenant_id=document.tenant_id,
        document_version_id=version.id,
        action=action,
        confidence=composite.composite,
        risk_score=risk.score,
        risk_band=risk.band,
        matched_policy_id=matched_id,
        model_provider=extraction.provider,
        model_name=extraction.model_name,
        reason=reason,
        metadata_json={
            "completeness": composite.completeness,
            "validation_score": composite.validation_score,
            "field_confidence": composite.field_confidence,
        },
    )
    session.add(decision)
    session.flush()
    outcome.decision = decision
    outcome.matched_policy_id = matched_id

    # ---- Apply decision to document status + maybe create a review task ----
    if action == DecisionAction.AUTO_APPROVE:
        document.status = DocumentStatus.AUTO_APPROVED
    elif action == DecisionAction.NEEDS_REVIEW:
        document.status = DocumentStatus.NEEDS_REVIEW
        outcome.review_task = _create_review_task(session, document, decision, version, reason, assign_to)
    elif action == DecisionAction.QUARANTINE:
        document.status = DocumentStatus.QUARANTINED
    elif action == DecisionAction.HOLD:
        document.status = DocumentStatus.HELD
    else:
        document.status = DocumentStatus.REJECTED

    _audit(
        session,
        document.tenant_id,
        action=f"decision.{action.value}",
        target=document,
        summary=reason,
        metadata={"matched_policy_id": matched_id, "confidence": composite.composite, "risk_score": risk.score},
    )
    session.flush()
    return outcome


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _create_version(session: Session, document: Document, parsed: ParsedDocument) -> DocumentVersion:
    existing = session.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == document.id)
    ).all()
    next_num = max((v.version_number for v in existing), default=0) + 1
    for v in existing:
        v.is_current = False
    version = DocumentVersion(
        document_id=document.id,
        version_number=next_num,
        raw_text=parsed.full_text,
        page_texts=[p.text for p in parsed.pages],
        is_current=True,
    )
    session.add(version)
    session.flush()
    return version


def _classify(
    session: Session,
    version: DocumentVersion,
    parsed: ParsedDocument,
    declared: str | None,
) -> DocumentClassification | None:
    if declared:
        cls = DocumentClassification(
            document_version_id=version.id,
            doc_type=declared,
            confidence=1.0,
            alternatives=[],
            classifier="declared",
        )
        session.add(cls)
        session.flush()
        return cls

    predictions = HeuristicClassifier().predict(parsed.full_text)
    if not predictions:
        return None
    top = predictions[0]
    cls = DocumentClassification(
        document_version_id=version.id,
        doc_type=top.doc_type,
        confidence=top.confidence,
        alternatives=[
            {"doc_type": p.doc_type, "confidence": p.confidence, "matched_terms": list(p.matched_terms)}
            for p in predictions[1:]
        ],
        classifier="heuristic",
    )
    session.add(cls)
    session.flush()
    return cls


def _extract(
    session: Session,
    version: DocumentVersion,
    doc_type: str,
    parsed: ParsedDocument,
) -> Extraction:
    schema = resolve_schema(doc_type)
    extractor = get_extractor()
    result = extractor.extract(parsed=parsed, schema=schema)

    row = Extraction(
        document_version_id=version.id,
        schema_name=schema.doc_type,
        schema_version=schema.version,
        provider=result.provider,
        model_name=result.model_name,
        prompt_version=result.prompt_version,
        status=ExtractionStatus.SUCCEEDED,
        fields=result.fields,
        field_confidence=result.field_confidence,
        completeness=result.completeness,
        average_field_confidence=result.average_field_confidence,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
        cost_usd=result.cost_usd,
        latency_ms=result.latency_ms,
    )
    session.add(row)
    session.flush()
    for ef in result.evidence:
        for ev in ef.evidence:
            session.add(
                EvidenceSpan(
                    extraction_id=row.id,
                    field_path=ef.path,
                    page=ev.page,
                    bbox=list(ev.bbox) if ev.bbox else None,
                    text_snippet=ev.text_snippet,
                    char_start=ev.char_start,
                    char_end=ev.char_end,
                    confidence=ev.confidence,
                )
            )
    session.flush()
    return row


def _load_active_policy_bundle(session: Session, tenant_id: uuid.UUID) -> PolicyEngine | None:
    definition = session.scalar(
        select(PolicyDefinition).where(
            PolicyDefinition.tenant_id == tenant_id,
            PolicyDefinition.is_enabled.is_(True),
        )
    )
    if definition is None:
        return None
    version = session.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.definition_id == definition.id, PolicyVersion.is_current.is_(True))
        .order_by(PolicyVersion.version_number.desc())
        .limit(1)
    )
    if version is None:
        return None
    try:
        bundle = parse_policy_bundle(version.yaml_source)
    except ValueError as exc:  # pragma: no cover - defensive
        _log.warning("policy_parse_failed", error=str(exc))
        return None
    return PolicyEngine(bundle)


def _create_review_task(
    session: Session,
    document: Document,
    decision: Decision,
    version: DocumentVersion,
    reason: str | None,
    assign_to: str | None,
) -> ReviewTask:
    task = ReviewTask(
        tenant_id=document.tenant_id,
        decision_id=decision.id,
        document_version_id=version.id,
        status=ReviewTaskStatus.OPEN,
        priority=_priority_for_risk(decision.risk_band),
        reason=reason,
        due_at=_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=3),
    )
    if assign_to:
        task.reason = f"Assign to: {assign_to}. {reason or ''}".strip()
    session.add(task)
    session.flush()
    return task


def _priority_for_risk(band: str) -> int:
    return {"critical": 1, "high": 3, "medium": 5, "low": 7}.get(band, 5)


def _audit(
    session: Session,
    tenant_id: uuid.UUID,
    *,
    action: str,
    target: Any,
    summary: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    target_type = type(target).__name__
    target_id = str(getattr(target, "id", "")) or None
    session.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_type="system",
            actor_id="pipeline",
            action=action,
            target_type=target_type,
            target_id=target_id,
            summary=summary,
            metadata_json=metadata or {},
        )
    )


def _to_extractionresult_shape(row: Extraction):
    """Adapt the DB row to the in-memory ExtractionResult shape used by risk scorer."""

    from vci_hub.extraction import ExtractionResult

    return ExtractionResult(
        schema_name=row.schema_name,
        schema_version=row.schema_version,
        provider=row.provider,
        model_name=row.model_name,
        prompt_version=row.prompt_version,
        fields=row.fields,
        field_confidence=row.field_confidence,
        evidence=[],
        completeness=row.completeness,
        average_field_confidence=row.average_field_confidence,
    )
