"""Discovery verified spans."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.compact.span_roles import _SpanRoles
    from domain_kernel.discovery.application.value_objects.span import Span
    from domain_kernel.discovery.domain.value_objects.schema_record_binding import (
        SchemaRecordBinding,
    )

__all__ = ["_VerifiedSpans"]


@dataclass(frozen=True, kw_only=True)
class _VerifiedSpans:
    """The issued spans resolved into witnesses and an optional record binding."""

    witnesses: tuple[Span, ...]
    roles: _SpanRoles | None
    record: SchemaRecordBinding | None
