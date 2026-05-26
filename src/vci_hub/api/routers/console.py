"""Operator console (Jinja2 + HTMX)."""

from __future__ import annotations

import datetime as _dt
import uuid

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import desc, func, select

from vci_hub.api.dependencies import DBSession, get_current_tenant, get_current_user
from vci_hub.api.templating import templates
from vci_hub.config import get_settings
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
    PolicyDefinition,
    PolicyVersion,
    ReviewAction,
    ReviewActionType,
    ReviewTask,
    ReviewTaskStatus,
    RiskScore,
    ValidationResult,
    VendorProfile,
)
from vci_hub.schemas import list_doc_types, resolve_schema

router = APIRouter(tags=["console"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _bounce_if_anonymous(request: Request, session) -> tuple[object, object] | RedirectResponse:
    user = get_current_user(request, session)
    if user is None:
        return RedirectResponse(url="/login")
    tenant = get_current_tenant(user, session)  # type: ignore[arg-type]
    return user, tenant


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved

    total_docs = session.scalar(
        select(func.count()).select_from(Document).where(Document.tenant_id == tenant.id)
    ) or 0
    auto_approved = session.scalar(
        select(func.count()).select_from(Document).where(
            Document.tenant_id == tenant.id, Document.status == DocumentStatus.AUTO_APPROVED
        )
    ) or 0
    needs_review = session.scalar(
        select(func.count()).select_from(ReviewTask).where(
            ReviewTask.tenant_id == tenant.id, ReviewTask.status == ReviewTaskStatus.OPEN
        )
    ) or 0
    quarantined = session.scalar(
        select(func.count()).select_from(Document).where(
            Document.tenant_id == tenant.id, Document.status == DocumentStatus.QUARANTINED
        )
    ) or 0
    avg_conf = session.scalar(
        select(func.avg(Decision.confidence)).where(Decision.tenant_id == tenant.id)
    )

    recent_docs = list(
        session.scalars(
            select(Document)
            .where(Document.tenant_id == tenant.id)
            .order_by(desc(Document.created_at))
            .limit(10)
        )
    )

    return templates.TemplateResponse(
        "console/dashboard.html",
        {
            "request": request,
            "user": user,
            "tenant": tenant,
            "stats": {
                "documents": total_docs,
                "auto_approved": auto_approved,
                "needs_review": needs_review,
                "quarantined": quarantined,
                "avg_confidence": float(avg_conf or 0.0),
            },
            "recent_docs": recent_docs,
        },
    )


# ---------------------------------------------------------------------------
# Upload page (HTML form, posts to /v1/documents)
# ---------------------------------------------------------------------------
@router.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    return templates.TemplateResponse(
        "console/upload.html",
        {
            "request": request,
            "user": user,
            "tenant": tenant,
            "doc_types": list_doc_types(),
        },
    )


# ---------------------------------------------------------------------------
# Documents list + detail
# ---------------------------------------------------------------------------
@router.get("/documents", response_class=HTMLResponse)
def documents_list(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved

    rows = list(
        session.scalars(
            select(Document)
            .where(Document.tenant_id == tenant.id)
            .order_by(desc(Document.created_at))
            .limit(200)
        )
    )
    return templates.TemplateResponse(
        "console/documents.html",
        {"request": request, "user": user, "tenant": tenant, "documents": rows},
    )


@router.get("/documents/{document_id}", response_class=HTMLResponse)
def document_detail(document_id: uuid.UUID, request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved

    doc = session.get(Document, document_id)
    if doc is None or doc.tenant_id != tenant.id:
        raise HTTPException(status_code=404, detail="Document not found")

    version = session.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id, DocumentVersion.is_current.is_(True))
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    classification = None
    extraction = None
    evidence_by_field: dict[str, list[EvidenceSpan]] = {}
    validations: list[ValidationResult] = []
    decision = None
    risk = None
    review = None
    if version is not None:
        classification = session.scalar(
            select(DocumentClassification)
            .where(DocumentClassification.document_version_id == version.id)
            .order_by(DocumentClassification.created_at.desc())
            .limit(1)
        )
        extraction = session.scalar(
            select(Extraction)
            .where(Extraction.document_version_id == version.id)
            .order_by(Extraction.created_at.desc())
            .limit(1)
        )
        if extraction is not None:
            for span in session.scalars(
                select(EvidenceSpan).where(EvidenceSpan.extraction_id == extraction.id)
            ):
                evidence_by_field.setdefault(span.field_path, []).append(span)
            validations = list(
                session.scalars(
                    select(ValidationResult).where(ValidationResult.extraction_id == extraction.id)
                )
            )
        decision = session.scalar(
            select(Decision)
            .where(Decision.document_version_id == version.id)
            .order_by(Decision.created_at.desc())
            .limit(1)
        )
        risk = session.scalar(
            select(RiskScore)
            .where(RiskScore.document_version_id == version.id)
            .order_by(RiskScore.created_at.desc())
            .limit(1)
        )
        review = session.scalar(
            select(ReviewTask)
            .where(ReviewTask.document_version_id == version.id)
            .order_by(ReviewTask.created_at.desc())
            .limit(1)
        )

    return templates.TemplateResponse(
        "console/document_detail.html",
        {
            "request": request,
            "user": user,
            "tenant": tenant,
            "doc": doc,
            "version": version,
            "classification": classification,
            "extraction": extraction,
            "evidence_by_field": evidence_by_field,
            "validations": validations,
            "decision": decision,
            "risk": risk,
            "review": review,
        },
    )


# ---------------------------------------------------------------------------
# Vendors
# ---------------------------------------------------------------------------
@router.get("/vendors", response_class=HTMLResponse)
def vendors_list(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    rows = list(
        session.scalars(
            select(VendorProfile)
            .where(VendorProfile.tenant_id == tenant.id)
            .order_by(VendorProfile.legal_name)
        )
    )
    return templates.TemplateResponse(
        "console/vendors.html",
        {"request": request, "user": user, "tenant": tenant, "vendors": rows},
    )


# ---------------------------------------------------------------------------
# Review queue + actions
# ---------------------------------------------------------------------------
@router.get("/review", response_class=HTMLResponse)
def review_queue(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    rows = list(
        session.scalars(
            select(ReviewTask)
            .where(ReviewTask.tenant_id == tenant.id, ReviewTask.status == ReviewTaskStatus.OPEN)
            .order_by(ReviewTask.priority, desc(ReviewTask.created_at))
            .limit(100)
        )
    )
    return templates.TemplateResponse(
        "console/review_queue.html",
        {"request": request, "user": user, "tenant": tenant, "tasks": rows},
    )


@router.post("/review/{task_id}/approve", response_model=None)
def review_approve(
    task_id: uuid.UUID,
    request: Request,
    session: DBSession,
    note: str | None = Form(default=None),
):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    task = session.get(ReviewTask, task_id)
    if task is None or task.tenant_id != tenant.id:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = ReviewTaskStatus.APPROVED
    doc = _doc_for_task(session, task)
    if doc:
        doc.status = DocumentStatus.FINALIZED
    session.add(
        ReviewAction(
            task_id=task.id,
            actor_id=user.id,
            actor_email=user.email,
            action_type=ReviewActionType.APPROVE,
            note=note,
        )
    )
    session.add(
        AuditLog(
            tenant_id=tenant.id,
            actor_type="user",
            actor_id=str(user.id),
            action="review.approved",
            target_type="ReviewTask",
            target_id=str(task.id),
            summary=note,
        )
    )
    session.commit()
    return RedirectResponse(url="/review", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/review/{task_id}/reject", response_model=None)
def review_reject(
    task_id: uuid.UUID,
    request: Request,
    session: DBSession,
    note: str | None = Form(default=None),
):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    task = session.get(ReviewTask, task_id)
    if task is None or task.tenant_id != tenant.id:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = ReviewTaskStatus.REJECTED
    doc = _doc_for_task(session, task)
    if doc:
        doc.status = DocumentStatus.REJECTED
    session.add(
        ReviewAction(
            task_id=task.id,
            actor_id=user.id,
            actor_email=user.email,
            action_type=ReviewActionType.REJECT,
            note=note,
        )
    )
    session.add(
        AuditLog(
            tenant_id=tenant.id,
            actor_type="user",
            actor_id=str(user.id),
            action="review.rejected",
            target_type="ReviewTask",
            target_id=str(task.id),
            summary=note,
        )
    )
    session.commit()
    return RedirectResponse(url="/review", status_code=status.HTTP_303_SEE_OTHER)


def _doc_for_task(session, task: ReviewTask) -> Document | None:
    version = session.get(DocumentVersion, task.document_version_id)
    if version is None:
        return None
    return session.get(Document, version.document_id)


# ---------------------------------------------------------------------------
# Quarantine
# ---------------------------------------------------------------------------
@router.get("/quarantine", response_class=HTMLResponse)
def quarantine_list(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    rows = list(
        session.scalars(
            select(Document)
            .where(Document.tenant_id == tenant.id, Document.status == DocumentStatus.QUARANTINED)
            .order_by(desc(Document.created_at))
            .limit(100)
        )
    )
    return templates.TemplateResponse(
        "console/quarantine.html",
        {"request": request, "user": user, "tenant": tenant, "documents": rows},
    )


# ---------------------------------------------------------------------------
# Policies + Schemas
# ---------------------------------------------------------------------------
@router.get("/policies", response_class=HTMLResponse)
def policies_page(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved

    definitions = list(
        session.scalars(
            select(PolicyDefinition)
            .where(PolicyDefinition.tenant_id == tenant.id)
            .order_by(PolicyDefinition.name)
        )
    )
    bundles = []
    for d in definitions:
        current = session.scalar(
            select(PolicyVersion)
            .where(PolicyVersion.definition_id == d.id, PolicyVersion.is_current.is_(True))
            .order_by(PolicyVersion.version_number.desc())
            .limit(1)
        )
        bundles.append({"definition": d, "version": current})
    return templates.TemplateResponse(
        "console/policies.html",
        {"request": request, "user": user, "tenant": tenant, "bundles": bundles},
    )


@router.get("/schemas", response_class=HTMLResponse)
def schemas_page(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    bundles = []
    for dt in list_doc_types():
        schema = resolve_schema(dt)
        bundles.append({
            "doc_type": dt,
            "title": schema.title,
            "description": schema.description,
            "field_count": len(schema.fields),
            "rule_count": len(schema.rules),
            "yaml": schema.to_yaml(),
            "content_hash": schema.content_hash(),
        })
    return templates.TemplateResponse(
        "console/schemas.html",
        {"request": request, "user": user, "tenant": tenant, "schemas": bundles},
    )


# ---------------------------------------------------------------------------
# Connectors page (system + tenant accounts)
# ---------------------------------------------------------------------------
@router.get("/connectors", response_class=HTMLResponse)
def connectors_page(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    s = get_settings()
    providers = [
        {"name": "anthropic", "configured": not s.anthropic_api_key.startswith("__PLACEHOLDER__")},
        {"name": "openai", "configured": not s.openai_api_key.startswith("__PLACEHOLDER__")},
        {"name": "ollama", "configured": s.ollama_base_url and s.ollama_base_url != ""},
        {"name": "slack", "configured": not s.slack_webhook_url.startswith("__PLACEHOLDER__")},
        {"name": "hubspot", "configured": not s.hubspot_private_app_token.startswith("__PLACEHOLDER__")},
        {"name": "revops_hub", "configured": not s.revops_hub_webhook_url.startswith("__PLACEHOLDER__")},
    ]
    return templates.TemplateResponse(
        "console/connectors.html",
        {
            "request": request,
            "user": user,
            "tenant": tenant,
            "connector_mode": s.connector_mode,
            "llm_provider": s.llm_provider,
            "providers": providers,
        },
    )


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------
@router.get("/audit", response_class=HTMLResponse)
def audit_log(request: Request, session: DBSession):
    resolved = _bounce_if_anonymous(request, session)
    if isinstance(resolved, RedirectResponse):
        return resolved
    user, tenant = resolved
    rows = list(
        session.scalars(
            select(AuditLog)
            .where(AuditLog.tenant_id == tenant.id)
            .order_by(desc(AuditLog.created_at))
            .limit(200)
        )
    )
    return templates.TemplateResponse(
        "console/audit.html",
        {"request": request, "user": user, "tenant": tenant, "rows": rows},
    )
