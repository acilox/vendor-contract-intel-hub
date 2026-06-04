"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from vci_hub.config import get_settings
from vci_hub.security.encryption import get_cipher


@pytest.fixture(autouse=True)
def _reset_caches() -> Iterator[None]:
    get_settings.cache_clear()
    get_cipher.cache_clear()
    yield


@pytest.fixture
def pg_engine():
    """Provide a Postgres engine when VCI_TEST_POSTGRES_URL is set; otherwise skip."""

    url = os.environ.get("VCI_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set VCI_TEST_POSTGRES_URL to enable integration tests.")
    from sqlalchemy import create_engine

    import vci_hub.models  # noqa: F401
    from vci_hub.db.base import Base

    engine = create_engine(url, future=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()
