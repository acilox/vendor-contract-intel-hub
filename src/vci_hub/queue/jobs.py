"""RQ job definitions."""

from __future__ import annotations

import uuid

from rq.job import Job

from vci_hub.config import get_logger
from vci_hub.db import session_scope
from vci_hub.models import Document
from vci_hub.pipeline import process_document_record
from vci_hub.queue.client import get_queue

_log = get_logger(__name__)


def process_document_job(document_id: str) -> dict:
    did = uuid.UUID(document_id)
    _log.info("process_document_start", document_id=document_id)
    with session_scope() as session:
        doc = session.get(Document, did)
        if doc is None:
            return {"document_id": document_id, "status": "missing"}
        outcome = process_document_record(session, doc)
        decision = outcome.decision
        return {
            "document_id": document_id,
            "status": doc.status.value,
            "decision": decision.action.value if decision else None,
            "confidence": decision.confidence if decision else None,
            "risk_band": decision.risk_band if decision else None,
        }


def enqueue_document_processing(document_id: uuid.UUID | str) -> Job:
    queue = get_queue()
    return queue.enqueue(
        process_document_job,
        str(document_id),
        job_timeout=600,
        description=f"process_document:{document_id}",
    )
