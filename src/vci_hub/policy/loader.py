"""Load YAML policy bundles into the database as versioned definitions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from vci_hub.config import get_logger
from vci_hub.models import PolicyDefinition, PolicyVersion
from vci_hub.policy.dsl import PolicyBundle, parse_policy_bundle

_log = get_logger(__name__)


@dataclass
class PolicyLoadResult:
    name: str
    definition_id: uuid.UUID
    version_id: uuid.UUID
    version_number: int
    created_new_version: bool


def upsert_policy_bundle(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    bundle: PolicyBundle,
    yaml_source: str,
) -> PolicyLoadResult:
    definition = session.scalar(
        select(PolicyDefinition).where(
            PolicyDefinition.tenant_id == tenant_id,
            PolicyDefinition.name == bundle.name,
        )
    )
    if definition is None:
        definition = PolicyDefinition(
            tenant_id=tenant_id,
            name=bundle.name,
            description=bundle.description,
            is_enabled=True,
        )
        session.add(definition)
        session.flush()

    latest = session.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.definition_id == definition.id)
        .order_by(PolicyVersion.version_number.desc())
        .limit(1)
    )
    digest = bundle.content_hash()
    if latest is not None and latest.content_hash == digest:
        return PolicyLoadResult(
            name=bundle.name,
            definition_id=definition.id,
            version_id=latest.id,
            version_number=latest.version_number,
            created_new_version=False,
        )

    next_num = (latest.version_number + 1) if latest else 1
    if latest is not None:
        session.execute(
            PolicyVersion.__table__.update()
            .where(PolicyVersion.definition_id == definition.id)
            .values(is_current=False)
        )

    new_version = PolicyVersion(
        definition_id=definition.id,
        version_number=next_num,
        content_hash=digest,
        yaml_source=yaml_source,
        parsed_rules=[r.model_dump(mode="json") for r in bundle.rules],
        is_current=True,
    )
    session.add(new_version)
    session.flush()

    definition.description = bundle.description
    return PolicyLoadResult(
        name=bundle.name,
        definition_id=definition.id,
        version_id=new_version.id,
        version_number=new_version.version_number,
        created_new_version=True,
    )


def load_policies_from_dir(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    directory: str | Path,
) -> list[PolicyLoadResult]:
    path = Path(directory)
    if not path.exists():
        _log.warning("policy_dir_missing", directory=str(path))
        return []
    results: list[PolicyLoadResult] = []
    for yaml_path in sorted(path.glob("*.yaml")):
        source = yaml_path.read_text(encoding="utf-8")
        bundle = parse_policy_bundle(source)
        result = upsert_policy_bundle(
            session, tenant_id=tenant_id, bundle=bundle, yaml_source=source
        )
        _log.info(
            "policy_loaded",
            path=str(yaml_path),
            name=result.name,
            version=result.version_number,
            new=result.created_new_version,
        )
        results.append(result)
    return results
