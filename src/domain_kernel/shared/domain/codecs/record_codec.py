"""Encode and restore exact, versioned SDK records."""

from __future__ import annotations

import json
from base64 import b64decode, b64encode
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from math import isfinite
from typing import TYPE_CHECKING, final

from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.historical_projection import HistoricalProjection
from domain_kernel.shared.domain.codecs.record_fields import RecordFields
from domain_kernel.shared.domain.codecs.record_projection import RecordProjection
from domain_kernel.shared.domain.codecs.record_restoration import RecordRestoration
from domain_kernel.shared.domain.codecs.wire_record_name import WireRecordName
from domain_kernel.shared.domain.value_objects.projection_metadata import (
    ProjectionMetadata,
    unassessed_projection,
)
from domain_kernel.shared.validators.sequence_validation import SequenceValidation

if TYPE_CHECKING:
    from domain_kernel.shared.json_value import JsonValue

from domain_kernel.shared.domain.codecs.record_registry import (
    ENUM_TYPES,
    OMIT_EMPTY_GROUP_FIELDS,
    RECORD_TYPES,
)

_PROJECTION = RecordProjection(
    records=RECORD_TYPES, enums=ENUM_TYPES, omissions=OMIT_EMPTY_GROUP_FIELDS
)
_HISTORICAL = HistoricalProjection(
    records=RECORD_TYPES,
    enums=ENUM_TYPES,
    omissions={
        **OMIT_EMPTY_GROUP_FIELDS,
        "SchemaArtifactMetadata": frozenset({"assessment_hash"}),
        "SemanticArtifactMetadata": frozenset({"assessment_hash", "manifest"}),
        "KeyEnforcementObligation": frozenset({"attributes"}),
        "ReferenceTargetObligation": frozenset({"target"}),
        "RelationshipEnforcementObligation": frozenset({"source", "target", "cardinality"}),
    },
)

_SCALAR_MARKERS = frozenset({"time", "date", "decimal", "float", "bytes"})


@final
class RecordCodec:
    """Encode canonical SDK records and restore their stored identities."""

    @staticmethod
    def to_value(
        *,
        value: object,
        root_type: type[object] | None = None,
        utc_times: bool = False,
    ) -> JsonValue:
        """Encode one supported authored value, retaining exact nested types.

        Args:
            value: A supported scalar, sequence or SDK record to encode.
            root_type: An additional record type permitted for the outer value only.
            utc_times: Whether to normalize aware datetimes to UTC throughout the value.

        Raises:
            TypeError: A value has a type the record format cannot encode.
            ValueError: A scalar has no supported canonical representation.
        """
        projection = (
            _HISTORICAL
            if isinstance(value, ProjectionMetadata) and unassessed_projection(metadata=value)
            else _PROJECTION
        )
        return projection.project(value=value, root_type=root_type, utc_times=utc_times)

    @staticmethod
    def encode(*, value: object, root_type: type[object] | None = None) -> bytes:
        """Encode the canonical versioned form used by durable modeling state."""
        return CanonicalJson.encode(
            value={"version": 1, "record": RecordCodec.to_value(value=value, root_type=root_type)}
        )

    @staticmethod
    def envelope_version(*, content: bytes) -> int | None:
        """Read only a bounded integer version for reporting a failed restore."""
        try:
            raw = RecordCodec._decode_json(content=content)
        except (ValueError, RecursionError):
            return None
        version = raw.get("version") if isinstance(raw, dict) else None
        if type(version) is int and 0 <= version <= 2**31 - 1:
            return version
        return None

    @staticmethod
    def decode[T](
        *,
        content: bytes,
        expected: type[T],
        root_type: type[object] | None = None,
    ) -> T:
        """Restore an exact supported record from canonical bytes.

        Args:
            content: Versioned canonical bytes in the current format.
            expected: Type the restored value must match.
            root_type: Additional record type permitted at the outer level only.

        Raises:
            TypeError: A stored record has unsupported fields or field types.
            ValueError: The envelope, restored type or canonical bytes fail verification.
        """
        raw = RecordCodec._decode_json(content=content)
        if not isinstance(raw, dict) or raw.get("version") != 1 or "record" not in raw:
            raise ValueError("Stored data has an unsupported modeling record version")

        loaded = RecordCodec._restore(value=raw["record"], root_type=root_type)
        if (
            not isinstance(loaded, expected)
            or RecordCodec.encode(value=loaded, root_type=root_type) != content
        ):
            raise ValueError("Stored data does not match its canonical SDK record")

        return loaded

    @staticmethod
    def _restore(*, value: JsonValue, root_type: type[object] | None = None) -> object:
        """Restore nested values while allowing the caller-supplied type at the root only."""
        if isinstance(value, dict):
            return RecordCodec._restore_object(value=value, root_type=root_type)
        if isinstance(value, Sequence) and SequenceValidation.is_non_string_sequence(value=value):
            return tuple(RecordCodec._restore(value=item) for item in value)

        return value

    @staticmethod
    def _restore_scalar(*, value: dict[str, JsonValue]) -> object:
        """Decode one tagged scalar and reject malformed or noncanonical values."""
        if set(value) == {"bytes"} and isinstance(encoded := value["bytes"], str):
            decoded = b64decode(encoded, validate=True)
            if b64encode(decoded).decode("ascii") == encoded:
                return decoded

        if set(value) == {"time"} and isinstance(time := value["time"], str):
            return datetime.fromisoformat(time)
        if set(value) == {"date"} and isinstance(day := value["date"], str):
            return date.fromisoformat(day)
        if set(value) == {"decimal"} and isinstance(decimal := value["decimal"], str):
            return Decimal(decimal)

        if set(value) == {"float"} and isinstance(scalar := value["float"], str):
            number = float.fromhex(scalar)
            if isfinite(number) and number.hex() == scalar:
                return number

        raise ValueError("Stored data contains a malformed scalar")

    @staticmethod
    def _restore_object(
        *,
        value: dict[str, JsonValue],
        root_type: type[object] | None,
    ) -> object:
        """Restore a registered enum or record from its tag and exact encoded fields."""
        if set(value) == {"enum", "value"}:
            tag, scalar = value["enum"], value["value"]
            if isinstance(tag, str) and isinstance(scalar, str) and tag in ENUM_TYPES:
                return ENUM_TYPES[tag](scalar)
        elif _SCALAR_MARKERS.intersection(value):
            return RecordCodec._restore_scalar(value=value)
        elif set(value) == {"record", "fields"}:
            tag, attributes = value["record"], value["fields"]
            if isinstance(tag, str) and isinstance(attributes, dict):
                record = RECORD_TYPES.get(tag)
                if root_type is not None and WireRecordName.for_type(record=root_type) == tag:
                    record = root_type

                if record is not None:
                    return RecordCodec._restore_record(record=record, attributes=attributes)

        raise ValueError("Stored data contains an invalid SDK record")

    @staticmethod
    def _restore_record(*, record: type[object], attributes: dict[str, JsonValue]) -> object:
        """Check each nested value before a constructor can accept a mistyped field."""
        checks = RecordFields.checks(record=record)
        restored: dict[str, object] = {}
        for name, field in attributes.items():
            value = RecordCodec._restore(value=field)
            # Constructors reject undeclared arguments and enforce domain invariants.
            if (matches := checks.get(name)) is not None and not matches(value):
                message = f"Invalid stored {record.__name__}.{name}"
                raise TypeError(message)
            restored[name] = value
        return RecordRestoration.construct_record(record=record, attributes=restored)

    @staticmethod
    def _decode_json(*, content: bytes) -> JsonValue:
        """Decode persisted JSON into the primitive values accepted by the record reader."""
        # The standard JSON parser creates primitive values, arrays and string-keyed objects.
        return json.loads(content)  # pyright: ignore[reportAny]
