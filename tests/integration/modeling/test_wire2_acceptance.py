"""Reproduce acceptance outcomes from independently sealed wire 2.0 candidates."""

import pytest

import domain_kernel as dk
from domain_kernel.modeling.application.portable.bundle import DomainModelBundle
from tests.integration.modeling.fixtures.wire2.reference import (
    Value,
    checksum,
    choice,
    definition,
    encode,
    hash_of,
    member,
    record,
    release,
    scalar,
    seal,
)

pytestmark = pytest.mark.integration
_MANUAL = record("ManualCriterion", kind="manual_criterion")
_EVALUATOR = hash_of({"model_acceptance": 1})


def _checked_candidate(
    *, requirement: str, outcome: str, predicate: Value = _MANUAL, evaluator: str = _EVALUATOR
) -> bytes:
    check = record(
        "AcceptanceCheckDefinition",
        kind=choice("DefinitionKind", "acceptance_check"),
        statement=scalar("MeaningText", "Check the product and supplier."),
        requirement=choice("CheckRequirement", requirement),
        predicate=predicate,
    )
    doc = release(
        "catalogue",
        [
            definition("inspection", "catalogue", body=check),
            definition("product", "catalogue"),
            definition("supplier", "catalogue"),
        ],
    )
    publication = member(doc, "publication")
    member(publication, "validation")["acceptance"] = [
        {
            "definition_id": "inspection",
            "candidate_hash": member(publication, "candidate")["content_hash"],
            "evaluator_fingerprint": evaluator,
            "outcome": outcome,
        }
    ]
    seal(doc)
    return encode(doc)


def test_advisory_manual_criterion_preserves_the_evaluator_and_outcome() -> None:
    raw = _checked_candidate(requirement="advisory", outcome="unknown")
    assert DomainModelBundle.deserialize(payload=raw).serialize() == raw

    changed = _checked_candidate(
        requirement="advisory", outcome="unknown", evaluator=checksum(b"different evaluator")
    )
    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=changed)
    assert caught.value.issues[0].code == "acceptance_binding"


@pytest.mark.parametrize(
    ("requirement", "outcome"),
    [("required", "pass"), ("required", "unknown"), ("advisory", "pass")],
)
def test_manual_criterion_cannot_pass_or_satisfy_a_requirement(
    requirement: str, outcome: str
) -> None:
    raw = _checked_candidate(requirement=requirement, outcome=outcome)
    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=raw)
    assert caught.value.issues[0].code == "acceptance_binding"


def test_required_distinctness_passes_only_for_different_targets() -> None:
    def checked_pair(right: str) -> bytes:
        predicate = record(
            "DistinctDefinitionsCheck",
            kind="distinct_definitions",
            left=scalar("DefinitionId", "product"),
            right=scalar("DefinitionId", right),
        )
        return _checked_candidate(requirement="required", outcome="pass", predicate=predicate)

    raw = checked_pair("supplier")
    assert DomainModelBundle.deserialize(payload=raw).serialize() == raw

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=checked_pair("product"))
    assert caught.value.issues[0].code == "acceptance_binding"
