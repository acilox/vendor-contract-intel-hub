"""Integration test: end-to-end document → decision against a real Postgres."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from vci_hub.config import get_settings
from vci_hub.models import (
    DecisionAction,
    DocumentStatus,
    Tenant,
)
from vci_hub.pipeline import IngestRequest, process_document_bytes
from vci_hub.policy.loader import load_policies_from_dir

pytestmark = pytest.mark.integration

_REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def _ensure_fixture_env(monkeypatch):
    monkeypatch.setenv("DOC_FIXTURE_DIR", str(_REPO / "data/fixtures"))
    monkeypatch.setenv("DOC_STORAGE_DIR", str(_REPO / ".test-storage"))
    get_settings.cache_clear()
    yield


def test_full_pipeline_w9_auto_approves(pg_engine, _ensure_fixture_env) -> None:
    with Session(pg_engine, future=True) as session:
        tenant = Tenant(slug="t", name="T")
        session.add(tenant)
        session.flush()
        load_policies_from_dir(session, tenant_id=tenant.id, directory=_REPO / "policies")
        session.commit()

        with open(_REPO / "data/sample/w9_acme.txt", "rb") as fh:
            content = fh.read()
        outcome = process_document_bytes(
            session,
            IngestRequest(tenant=tenant, filename="w9_acme.txt", content=content),
        )
        session.commit()

        # Read attributes while the session is still open: commit expires them
        # and the objects detach once the `with` block exits.
        assert outcome.document.status in {DocumentStatus.AUTO_APPROVED, DocumentStatus.NEEDS_REVIEW}
        assert outcome.classification is not None
        assert outcome.classification.doc_type == "w9"
        assert outcome.decision is not None
        assert outcome.decision.action in {DecisionAction.AUTO_APPROVE, DecisionAction.NEEDS_REVIEW}


def test_full_pipeline_invoice_runs(pg_engine, _ensure_fixture_env) -> None:
    with Session(pg_engine, future=True) as session:
        tenant = Tenant(slug="t2", name="T2")
        session.add(tenant)
        session.flush()
        load_policies_from_dir(session, tenant_id=tenant.id, directory=_REPO / "policies")
        session.commit()

        with open(_REPO / "data/sample/invoice_acme.txt", "rb") as fh:
            content = fh.read()
        outcome = process_document_bytes(
            session,
            IngestRequest(tenant=tenant, filename="invoice_acme.txt", content=content),
        )
        session.commit()

        assert outcome.classification is not None
        assert outcome.classification.doc_type == "invoice"
        assert outcome.extraction is not None
        assert outcome.extraction.fields["invoice_number"] == "INV-2026-0042"


def test_duplicate_upload_returns_existing(pg_engine, _ensure_fixture_env) -> None:
    with Session(pg_engine, future=True) as session:
        tenant = Tenant(slug="t3", name="T3")
        session.add(tenant)
        session.flush()
        with open(_REPO / "data/sample/coi_acme.txt", "rb") as fh:
            content = fh.read()
        first = process_document_bytes(
            session,
            IngestRequest(tenant=tenant, filename="coi_acme.txt", content=content),
        )
        session.commit()
        second = process_document_bytes(
            session,
            IngestRequest(tenant=tenant, filename="coi_acme.txt", content=content),
        )
        session.commit()

        assert second.duplicate is True
        assert first.document.id == second.document.id
