"""Resolve the field contracts of the closed SDK record registry."""

from __future__ import annotations

import typing
from collections.abc import Sequence
from functools import cache
from types import UnionType
from typing import (
    TYPE_CHECKING,
    Literal,
    TypeAliasType,
    TypeIs,
    TypeVar,
    final,
    get_args,
    get_origin,
)

from domain_kernel.discovery.domain.types.observation_modality import ObservationModality
from domain_kernel.discovery.domain.types.source_role import SourceRole
from domain_kernel.review.domain.decisions import ReviewAction
from domain_kernel.shared.domain.codecs.record_registry import ENUM_TYPES, RECORD_TYPES
from domain_kernel.shared.domain.codecs.record_restoration import RecordRestoration
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.types.acceptance_predicate import AcceptancePredicate
from domain_kernel.shared.domain.types.attribute_type import AttributeType
from domain_kernel.shared.domain.types.company_definition_reference import (
    CompanyDefinitionReference,
)
from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
from domain_kernel.shared.domain.types.definition_body import DefinitionBody
from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
from domain_kernel.shared.domain.types.mapping_correction_action import MappingCorrectionAction
from domain_kernel.shared.domain.types.planned_operation import PlannedOperation
from domain_kernel.shared.domain.types.process_node import ProcessNode
from domain_kernel.shared.domain.types.process_node_id import ProcessNodeId
from domain_kernel.shared.domain.types.scalar_data_type import ScalarDataType
from domain_kernel.shared.domain.types.semantic_term import SemanticTerm
from domain_kernel.shared.domain.types.snapshot_reference import SnapshotReference
from domain_kernel.sources.domain.parsed import CellValue, EvidenceLocator, ParsedPart

if TYPE_CHECKING:
    from collections.abc import Callable

type _Check = Callable[[object], bool]


_SYMBOLS = {
    symbol.__name__: symbol
    for symbol in (
        *RECORD_TYPES.values(),
        *ENUM_TYPES.values(),
        AcceptancePredicate,
        AttributeType,
        CellValue,
        CompanyDefinitionReference,
        ConsumerObligation,
        DefinitionBody,
        DefinitionReference,
        EvidenceLocator,
        MappingCorrectionAction,
        ObservationModality,
        ParsedPart,
        PlannedOperation,
        ProcessNode,
        ProcessNodeId,
        ReviewAction,
        ScalarDataType,
        SemanticTerm,
        SnapshotReference,
        SourceRole,
    )
}


@final
class RecordFields:
    """Resolve trusted SDK annotations independently of the untrusted field values."""

    @staticmethod
    @cache
    def checks(*, record: type[object]) -> dict[str, _Check]:
        """Compile once per SDK type. The codec restores each child before its parent."""
        hints = RecordRestoration.field_types(record=record, symbols=_SYMBOLS)
        return {name: _check(hint=hint) for name, hint in hints.items()}


def _is_tuple(value: object) -> TypeIs[tuple[object, ...]]:
    return isinstance(value, tuple)


def _check(*, hint: object) -> _Check:
    """Match the exact types produced by the record codec, without coercion."""
    if isinstance(hint, type):
        return lambda value: type(value) is hint
    if isinstance(hint, (TypeAliasType, TypeVar)):
        return _check(hint=RecordRestoration.expand_alias(hint=hint))
    origin: object = get_origin(hint)
    args: tuple[object, ...] = get_args(hint)
    # In Python 3.13, a union containing a parameterized Definition has typing.Union origin.
    if origin is UnionType or origin is typing.Union:  # pyright: ignore[reportDeprecated]
        choices = tuple(_check(hint=item) for item in args)
        return lambda value: any(matches(value) for matches in choices)
    if origin is Literal:
        return lambda value: any(type(value) is type(item) and value == item for item in args)
    if origin is Sequence or origin is tuple:
        return _sequence_check(origin=origin, args=args)
    if origin is Definition:
        body = _check(hint=args[0])
        return lambda value: type(value) is Definition and body(value.body)
    raise TypeError("Unsupported SDK record field type")


def _sequence_check(*, origin: object, args: tuple[object, ...]) -> _Check:
    """Distinguish repeated items from fixed-position pairs and empty tuples."""
    if origin is Sequence or args[1:] == (Ellipsis,):
        member = _check(hint=args[0])
        return lambda value: _is_tuple(value) and all(member(item) for item in value)
    members = tuple(_check(hint=item) for item in args)
    return lambda value: (
        _is_tuple(value)
        and len(value) == len(members)
        and all(matches(item) for matches, item in zip(members, value, strict=True))
    )
