"""Generated permutations and material deltas over actual typed definition snapshots."""

from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import domain_kernel as dk
from tests.support.modeling.attribution import approved, decision_body, evidence, witnesses

_CITATIONS = tuple(evidence(name) for name in ("estimate", "tax", "domestic"))
_BODY = decision_body()
_ORIGIN = dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED)
_GROUP = witnesses(*_CITATIONS)
_BASE = approved(
    _BODY, dk.ProposedSupport(origin=_ORIGIN, evidence=(_GROUP,)), citations=_CITATIONS
)


@settings(max_examples=40)
@given(orders=st.lists(st.permutations((0, 1, 2)), min_size=1, max_size=8))
def test_unordered_members_and_evidence_never_change_meaning(orders: list[list[int]]) -> None:
    value = _BASE
    assert _BASE.support is not None
    for order in orders:
        assert value.support is not None
        assert isinstance(value.body, dk.BusinessDecisionDefinition)
        rule = value.body.rules[0]
        reordered = replace(rule, condition_ids=tuple(reversed(rule.condition_ids)))
        citations = tuple(value.evidence[index] for index in order)
        value = replace(
            value,
            evidence=citations,
            body=replace(value.body, rules=(reordered,)),
            support=replace(value.support, evidence=(witnesses(*reversed(citations)),)),
        )
        assert value.support is not None
        assert value.support.content_digest == _BASE.support.content_digest
        assert value.support.binding_digest == _BASE.support.binding_digest
        assert value.decision_ids == _BASE.decision_ids
        with pytest.raises(ValueError, match="incomplete_witness_group"):
            _ = replace(value, evidence=citations[:-1])
