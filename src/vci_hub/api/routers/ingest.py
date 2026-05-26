"""Document ingestion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from vci_hub.api.dependencies import DBSession, get_current_user
from vci_hub.config import get_logger
from vci_hub.models import Tenant
from vci_hub.pipeline import IngestRequest, process_document_bytes

_log = get_logger("ingest")
router = APIRouter(prefix="/v1/documents", tags=["ingest"])


def _resolve_tenant_for_user(session, request: Request) -> Tenant:
    user = get_current_user(request, session)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    tenant = session.get(Tenant, user.tenant_id)
    if tenant is None or not tenant.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant inactive")
    return tenant


@router.post("", response_model=None)
async def upload_document(
    request: Request,
    session: DBSession,
    file: UploadFile = File(...),
    declared_doc_type: str | None = Form(default=None),
    redirect: bool = Form(default=False),
):
    tenant = _resolve_tenant_for_user(session, request)
    payload = await file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="Empty upload")
    outcome = process_document_bytes(
        session,
        IngestRequest(
            tenant=tenant,
            filename=file.filename or "upload.bin",
            content=payload,
            source_channel="upload",
            declared_doc_type=declared_doc_type or None,
        ),
    )
    session.commit()
    doc = outcome.document

    if redirect:
        return RedirectResponse(
            url=f"/documents/{doc.id}", status_code=status.HTTP_303_SEE_OTHER
        )

    return {
        "document_id": str(doc.id),
        "status": doc.status.value,
        "duplicate": outcome.duplicate,
        "doc_type": outcome.classification.doc_type if outcome.classification else None,
        "confidence": outcome.decision.confidence if outcome.decision else None,
        "risk_band": outcome.decision.risk_band if outcome.decision else None,
        "decision": outcome.decision.action.value if outcome.decision else None,
        "matched_policy_id": outcome.matched_policy_id,
        "error": outcome.error,
    }
