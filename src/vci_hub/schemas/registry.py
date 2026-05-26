"""Schema registry — singleton with pluggable doc types."""

from __future__ import annotations

from functools import lru_cache

from vci_hub.schemas.base import SchemaDescriptor


class SchemaNotFoundError(KeyError):
    pass


class SchemaRegistry:
    def __init__(self) -> None:
        self._by_type: dict[str, dict[int, SchemaDescriptor]] = {}

    def register(self, schema: SchemaDescriptor) -> None:
        bucket = self._by_type.setdefault(schema.doc_type, {})
        bucket[schema.version] = schema

    def list_doc_types(self) -> list[str]:
        return sorted(self._by_type)

    def latest(self, doc_type: str) -> SchemaDescriptor:
        bucket = self._by_type.get(doc_type)
        if not bucket:
            raise SchemaNotFoundError(doc_type)
        latest_version = max(bucket)
        return bucket[latest_version]

    def get(self, doc_type: str, version: int) -> SchemaDescriptor:
        try:
            return self._by_type[doc_type][version]
        except KeyError as exc:
            raise SchemaNotFoundError(f"{doc_type} v{version}") from exc


@lru_cache(maxsize=1)
def get_registry() -> SchemaRegistry:
    return SchemaRegistry()


def list_doc_types() -> list[str]:
    return get_registry().list_doc_types()


def resolve_schema(doc_type: str, version: int | None = None) -> SchemaDescriptor:
    reg = get_registry()
    return reg.get(doc_type, version) if version is not None else reg.latest(doc_type)
