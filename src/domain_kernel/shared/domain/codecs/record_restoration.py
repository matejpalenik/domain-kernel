"""Restore stored snapshot identities through their exact typed constructors."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Never, TypeAliasType, TypeVar, final, get_type_hints

from domain_kernel.reference_packs.domain.contracts import Pattern
from domain_kernel.review.domain.decisions import MapToReference
from domain_kernel.shared.domain.entities.activity import Activity
from domain_kernel.shared.domain.entities.attribute_definition import AttributeDefinition
from domain_kernel.shared.domain.entities.condition import Condition
from domain_kernel.shared.domain.entities.event import Event
from domain_kernel.shared.domain.entities.flow import Flow
from domain_kernel.shared.domain.entities.gateway import Gateway
from domain_kernel.shared.domain.entities.key_definition import KeyDefinition
from domain_kernel.shared.domain.entities.role import Role

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

_RESTORE_FIELDS: dict[str, Callable[..., object]] = {
    "Activity": Activity.restore,
    "Condition": Condition.restore,
    "Event": Event.restore,
    "Flow": Flow.restore,
    "Gateway": Gateway.restore,
    "Role": Role.restore,
    "MapToReference": MapToReference.restore,
    "Pattern": Pattern.restore,
    # Persistence validates the original nominal IDs through the same domain invariants.
    "AttributeDefinition": AttributeDefinition._from_snapshot,  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    "KeyDefinition": KeyDefinition._from_snapshot,  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
}


@final
class RecordRestoration:
    """Construct stored snapshots using their exact typed restore paths."""

    @staticmethod
    def field_types(*, record: type[object], symbols: Mapping[str, object]) -> dict[str, object]:
        """Resolve type-only names from the declaring module and the codec's closed registry."""
        if not is_dataclass(record):
            raise TypeError("Wire records must declare dataclass fields")
        namespace: dict[str, object] = dict(vars(sys.modules[record.__module__]))
        namespace.update(symbols)
        namespace.update({"Sequence": Sequence, "Never": Never, "datetime": datetime, "date": date})
        hints: dict[str, object] = get_type_hints(record, globalns=namespace)
        return {field.name: hints[field.name] for field in fields(record)}

    @staticmethod
    def expand_alias(*, hint: object) -> object:
        """Resolve the declared type or default parameter of an SDK field."""
        if isinstance(hint, TypeVar):
            default: object = hint.__default__  # pyright: ignore[reportAny] - Stdlib TypeVar reflection.
            return default
        if not isinstance(hint, TypeAliasType):
            return hint
        expanded: object = hint.__value__  # pyright: ignore[reportAny] - Stdlib alias reflection.
        return expanded

    @staticmethod
    def construct_record(*, record: type[object], attributes: Mapping[str, object]) -> object:
        """Restore fields without generating replacements for persisted identities."""
        restore = _RESTORE_FIELDS.get(record.__name__)
        if restore is not None:
            return restore(**attributes)
        if not is_dataclass(record):
            return record(**attributes)
        inputs = dict(attributes)
        for member in fields(record):
            if member.init or member.name not in inputs:
                continue
            # Fixed tags are still part of the serialized contract. Never discard a forgery.
            supplied = inputs.pop(member.name)
            if type(supplied) is not type(member.default) or supplied != member.default:
                message = f"Invalid stored {record.__name__}.{member.name}"
                raise ValueError(message)
        return record(**inputs)
