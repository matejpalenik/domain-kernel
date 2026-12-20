"""Canonical projection shared by trusted domain digests and the closed record encoder."""

from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass, fields, is_dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from typing import TYPE_CHECKING, TypeGuard

from domain_kernel.shared.domain.codecs.decimal_text import DecimalText
from domain_kernel.shared.domain.codecs.wire_record_name import WireRecordName
from domain_kernel.shared.validators.sequence_validation import SequenceValidation

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from domain_kernel.shared.json_value import JsonValue


@dataclass(frozen=True, kw_only=True)
class RecordProjection:
    """The storage codec always supplies both registries. Domain projections include all fields."""

    records: Mapping[str, type[object]] | None
    enums: Mapping[str, type[StrEnum]] | None
    omissions: Mapping[str, frozenset[str]]

    def project(
        self, *, value: object, utc_times: bool, root_type: type[object] | None = None
    ) -> JsonValue:
        """Encode a recursive value without importing the domain record registry."""
        tag = WireRecordName.for_type(record=type(value))
        if isinstance(value, StrEnum) and (
            self.enums is None or self.enums.get(tag) is type(value)
        ):
            return {"enum": tag, "value": value.value}

        if value is None or type(value) is str or type(value) is int or type(value) is bool:
            return value
        if type(value) is bytes:
            return {"bytes": b64encode(value).decode("ascii")}
        if isinstance(value, (date, Decimal, float)):
            return RecordProjection._scalar_record(value=value, utc_times=utc_times)

        if RecordProjection._is_record_sequence(value):
            return tuple(self.project(value=item, utc_times=utc_times) for item in value)

        if is_dataclass(value) and (
            self.records is None or self.records.get(tag) is type(value) or root_type is type(value)
        ):
            attributes: dict[str, JsonValue] = {}
            for field in fields(value):
                # Read fields only on the typed projection or a registered record.
                item: object = getattr(value, field.name)  # pyright: ignore[reportAny]
                if item is None and field.metadata.get("omit_none") is True:
                    continue
                if field.name in self.omissions.get(tag, ()) and item in (None, ()):
                    continue
                attributes[field.name] = self.project(value=item, utc_times=utc_times)

            return {"record": tag, "fields": attributes}

        message = f"Cannot persist an unsupported SDK record type: {tag}"
        raise TypeError(message)

    @staticmethod
    def _temporal_value(*, value: date | datetime, utc_times: bool) -> JsonValue:
        """Encode a date or a timestamp, optionally normalizing aware timestamps to UTC."""
        if isinstance(value, datetime):
            instant = (
                value.astimezone(UTC) if utc_times and value.utcoffset() is not None else value
            )
            return {"time": instant.isoformat()}
        return {"date": value.isoformat()}

    @staticmethod
    def _scalar_record(*, value: date | Decimal | float, utc_times: bool) -> JsonValue:
        """Preserve the exact decimal, floating-point or temporal value under a type tag."""
        if isinstance(value, date):
            return RecordProjection._temporal_value(value=value, utc_times=utc_times)
        if isinstance(value, Decimal):
            return {"decimal": DecimalText.canonical_decimal_text(value=value)}
        if not isfinite(value):
            raise ValueError("Use finite stored scalars")

        return {"float": float.hex(value)}

    @staticmethod
    def _is_record_sequence(value: object, /) -> TypeGuard[Sequence[object]]:
        """Distinguish arrays from text and binary data during recursive encoding."""
        return SequenceValidation.is_non_string_sequence(value=value)
