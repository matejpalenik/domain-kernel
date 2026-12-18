"""Derive reference positions from the actual SDK annotations independently of the vectors."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import is_dataclass
from types import UnionType
from typing import TypeAliasType, get_args, get_origin

import domain_kernel as dk
from domain_kernel.shared.domain.codecs.record_restoration import RecordRestoration
from domain_kernel.shared.domain.types.process_node import ProcessNode
from domain_kernel.shared.domain.types.semantic_term import SemanticTerm
from tests.support.discovery.pipeline.conformance import inventory

_SYMBOLS: dict[str, object] = {**vars(dk), "SemanticTerm": SemanticTerm, "ProcessNode": ProcessNode}
_REFERENCE_TYPES = (
    dk.DefinitionReference,
    dk.CompanyDefinitionReference,
    dk.DefinitionId,
    dk.ReferenceDefinitionId,
    dk.PinnedDefinitionReference,
    dk.AttributeId,
    dk.RoleId,
    dk.ConditionId,
    dk.ProcessNodeId,
    dk.OntologyDocumentPin,
    dk.RelationTypeRef,
)
_KEY_FIELDS = {"id", "code", "local_path", "output_values", "minimum", "maximum"}


def _slots(hint: object, path: str) -> set[str]:
    """Collect all typed reference leaves, including optional and unpopulated alternatives."""
    if hint in _REFERENCE_TYPES:
        return {path}
    if isinstance(hint, TypeAliasType):
        return _slots(RecordRestoration.expand_alias(hint=hint), path)
    origin: object = get_origin(hint)
    args: tuple[object, ...] = get_args(hint)
    if origin is UnionType:
        return set[str]().union(*(_slots(member, path) for member in args))
    if (origin is tuple or origin is Sequence) and args:
        return _slots(args[0], path + "[]")
    return _members(hint, path)


def _members(hint: object, path: str) -> set[str]:
    """Include natural keys, owner-local symbolic links and verified closure boundaries."""
    if hint is dk.OntologyClosure:
        return {
            path + "." + suffix
            for suffix in (
                "root",
                "documents[].document.pin",
                "imports[]",
                "contexts[]",
                "resources[].pin",
                "content_hash",
            )
        }
    if not isinstance(hint, type) or not is_dataclass(hint):
        return set()
    result: set[str] = set()
    for name, value in RecordRestoration.field_types(record=hint, symbols=_SYMBOLS).items():
        child = f"{path}.{name}" if path else name
        if name == "output_values":
            result.add(child + "[].key")
        elif name == "input_ids" and hint.__name__ == "Condition":
            result.add(child + "[]")
        elif name in _KEY_FIELDS and hint.__name__ != "CardinalityRule":
            result.add(child)
        else:
            result.update(_slots(value, child))
    return result


def test_inventory_includes_all_nested_reference_alternatives() -> None:
    _, rows = inventory()
    for row in rows:
        assert _slots(type(row.valid), "") == set(row.positions), row.key
        assert len(row.positions) == len(set(row.positions))
    for alias, expected in (
        (
            dk.AttributeType,
            {dk.ScalarValueType, dk.ConceptReferenceType, dk.StructuredValueType, dk.ValueSetType},
        ),
        (
            dk.AcceptancePredicate,
            {dk.ManualCriterion, dk.QuantityRequiredCheck, dk.DistinctDefinitionsCheck},
        ),
        (SemanticTerm, {dk.ModelTermReference, dk.OntologyTermReference}),
        (dk.ProcessNodeId, {dk.ActivityId, dk.GatewayId, dk.EventId}),
    ):
        assert set(get_args(RecordRestoration.expand_alias(hint=alias))) == expected
