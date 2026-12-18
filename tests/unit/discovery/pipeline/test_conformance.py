"""Test independently specified vectors through the same complete batch boundary."""

from dataclasses import replace
from typing import get_args

import pytest

import domain_kernel as dk
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.validators.definition_body_validation import (
    DefinitionBodyValidation,
)
from tests.support.discovery.pipeline.conformance import connected, inventory
from tests.support.discovery.pipeline.fixtures import QUALIFICATION, local, validate

SCOPE, ROWS = inventory()


def test_closed_vocabulary() -> None:
    assert {type(row.valid) for row in ROWS} == set(
        get_args(object.__getattribute__(dk.DefinitionBody, "__value__"))
    )
    assert {row.valid.kind for row in ROWS} == set(dk.DefinitionKind)
    for row in ROWS:
        DefinitionBodyValidation.require_definition_body(body=row.valid)
        edges = ShapeTraversalPolicy.shape_references(body=row.valid)
        assert tuple(".".join(map(str, e.path)) for e in edges) == row.edges


@pytest.mark.parametrize("index", range(len(ROWS)), ids=[row.key for row in ROWS])
def test_construct_reject_and_retain_each_kind(index: int) -> None:
    row = ROWS[index]
    original = connected(ROWS)
    result = validate(original, scope=SCOPE)
    restored = RecordCodec.decode(
        content=RecordCodec.encode(value=result.batch), expected=dk.ProposalBatch
    )
    assert restored.proposals[index].content.body == row.valid
    assert sorted(m.part.value for m in result.members if m.owner == local(row.key)) == sorted(
        row.members
    )
    assert result.support[index].qualifications == (QUALIFICATION,)
    with pytest.raises(dk.ProposalValidationError) as error:
        _ = validate(connected(ROWS, adverse=row.key), scope=SCOPE)
    assert error.value.issue.path[:2] == ("proposals", index)
    assert error.value.issue.code == row.refusal
    assert row.positions
    for member in result.members:
        if member.owner == local(row.key):
            selector = dk.AttributionSelector.select(
                body=row.valid, part=member.part, key=member.key, attribute_id=member.attribute_id
            )
            selector.check(body=restored.proposals[index].content.body)
    items = list(original.proposals)
    item = items[index]
    items[index] = replace(item, citations=())
    with pytest.raises(dk.ProposalValidationError, match="witness"):
        _ = validate(replace(original, proposals=tuple(items)), scope=SCOPE)
    edited = replace(QUALIFICATION, clause="Export only.")
    items[index] = replace(item, support=replace(item.support, qualifications=(edited,)))
    revised = validate(replace(original, proposals=tuple(items)), scope=SCOPE)
    assert revised.support[index].qualifications == (edited,)
    assert result.support[index] != revised.support[index]
