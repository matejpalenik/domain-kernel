"""The caller never receives a successful subset of a malformed response."""

from dataclasses import replace

import pytest

import domain_kernel as dk
from tests.support.discovery.pipeline.fixtures import QUALIFICATION, SCOPE, batch, propose, validate

SUPPLIER = propose("supplier", dk.ConceptDefinition())
COMPLETE = batch(SUPPLIER)


def test_closed_answer_validates_real_support() -> None:
    result = validate(COMPLETE)
    assert result.batch == COMPLETE
    assert result.batch is not COMPLETE
    assert result.support[0].qualifications == (QUALIFICATION,)
    assert result.support[0].origin == dk.SourcedOrigin(
        basis=dk.EvidenceBasis.DOCUMENTED, run_id=SCOPE.manifest.run_id
    )


@pytest.mark.parametrize(
    ("invalid", "code"),
    [
        (replace(COMPLETE, dispositions=()), "question_inventory"),
        (replace(COMPLETE, dispositions=COMPLETE.dispositions * 2), "question_inventory"),
        (replace(COMPLETE, outcome=dk.ProposalOutcome.PARTIAL), "outcome"),
        (replace(COMPLETE, contract_major=2), "contract_major"),
        (replace(COMPLETE, reported=dk.ReportedUsage(requests=-1)), "usage"),
        (batch(SUPPLIER, SUPPLIER), "duplicate_key"),
        (batch(replace(SUPPLIER, citations=())), "witness"),
        (batch(replace(SUPPLIER, question_ids=("alien",))), "question"),
    ],
)
def test_atomic_refusal(invalid: dk.ProposalBatch, code: str) -> None:
    with pytest.raises(dk.ProposalValidationError, match=code) as error:
        _ = validate(invalid)
    assert error.value.issue.path
