"""Bind optional LinkML resources to the portable schema operations."""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from domain_kernel.modeling.application.interchange import LinkmlAdapter
from domain_kernel.modeling.infrastructure.linkml_closure import verify_closure
from domain_kernel.modeling.infrastructure.linkml_documents import (
    adapter_mapping,
    encode,
    packaged_types,
)
from domain_kernel.modeling.infrastructure.mappers.linkml_import_mapper import LinkmlImportMapper

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.interchange import LinkmlSyntax, MappingDescriptor
    from domain_kernel.modeling.domain.linkml import SchemaDocument, SchemaImportResult
    from domain_kernel.modeling.domain.models import ModelInfo
    from domain_kernel.shared.json_value import JsonValue


@final
class NativeLinkmlAdapter(LinkmlAdapter):
    """Keep resource resolution and closure representations inside the adapter."""

    @override
    def mapping(self) -> MappingDescriptor:
        mapping = adapter_mapping()
        _ = packaged_types()
        return mapping

    @override
    def encode(self, *, raw: dict[str, JsonValue], syntax: LinkmlSyntax) -> bytes:
        return encode(raw=raw, syntax=syntax)

    @override
    def import_schema(
        self,
        *,
        document: SchemaDocument,
        dependencies: Sequence[SchemaDocument],
        model_info: ModelInfo,
        reason: str,
        max_bytes: int,
    ) -> SchemaImportResult:
        mapping = adapter_mapping()
        closure = verify_closure(document=document, dependencies=dependencies, max_bytes=max_bytes)
        return LinkmlImportMapper.from_closure(
            closure=closure, model_info=model_info, reason=reason, mapping=mapping
        )
