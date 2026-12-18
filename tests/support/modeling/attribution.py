"""Controlled reviewed examples shared by attribution and lifecycle checks."""

from dataclasses import replace
from datetime import UTC, datetime

import domain_kernel as dk
from domain_kernel.shared.domain.entities.definition import bind_support, meaning_digest
from tests.support.discovery.make_request import make_request

AT = datetime(2026, 1, 1, tzinfo=UTC)
AUTHOR = dk.AuthoredOrigin(actor="editor", at=AT, reason="Set a convention.", intent=True)
SCOPE = dk.ModelScope(
    project_id=dk.ProjectId(value="test-project"), model_id=dk.ModelId(value="fees")
)
MEANING = "Domestic freight excluding taxes."


def evidence(name: str) -> dk.Evidence:
    """Use a separate source revision for each citation."""
    return make_request(name=name, text=name, scope="freight", arm="local").inputs[0].evidence[0]


def witnesses(*items: dk.Evidence, selected: bool = True) -> dk.WitnessGroup:
    """Capture direct-source witnesses on the freight assertion."""
    return dk.WitnessGroup(
        selected=selected,
        witnesses=tuple(
            dk.EvidenceWitness.cite(evidence=item, meaning=MEANING, role=dk.WitnessRole.DIRECT)
            for item in items
        ),
    )


def decision_body() -> dk.BusinessDecisionDefinition:
    """Build a real table with a conjunctive pair of conditions."""
    target = dk.DefinitionId(value="estimate")
    conditions = tuple(
        dk.Condition(name=name, description=name, input_ids=("price",), expression=name)
        for name in ("domestic", "estimated")
    )
    return dk.BusinessDecisionDefinition(
        inputs=(
            dk.DecisionInput(
                id="price", name="Price", definition_id=target, data_type=dk.DataType.INTEGER
            ),
        ),
        outputs=(
            dk.DecisionOutput(
                id="tax", name="Tax", definition_id=target, data_type=dk.DataType.BOOLEAN
            ),
        ),
        conditions=conditions,
        rules=(
            dk.DecisionRule(
                id="excluded",
                condition_ids=tuple(item.id for item in conditions),
                output_values=(("tax", dk.DecisionValue(value=False)),),
            ),
        ),
    )


def process_body() -> dk.ProcessDefinition:
    """Build a complete start-task-end graph with stable flow identities."""
    start = dk.Event(name="received", kind=dk.EventKind.START)
    task = dk.Activity(name="check")
    end = dk.Event(name="checked", kind=dk.EventKind.END)
    return dk.ProcessDefinition(
        activities=(task,),
        events=(start, end),
        roles=(),
        flows=(
            dk.Flow(name="begin", source=start, target=task),
            dk.Flow(name="finish", source=task, target=end),
        ),
    )


def approved(
    body: dk.DefinitionBody,
    proposed: dk.ProposedSupport,
    *,
    citations: tuple[dk.Evidence, ...] = (),
) -> dk.Definition:
    """Build a controlled snapshot for constructor, selection and codec tests."""
    identity = dk.DecisionId(value="review")
    basis = (
        proposed.origin.basis
        if isinstance(proposed.origin, dk.SourcedOrigin)
        else dk.EvidenceBasis.HYPOTHESIS
    )
    draft = dk.Definition(
        scope=SCOPE,
        id=dk.DefinitionId(value="charge"),
        revision=1,
        name="charge",
        display_name="Charge",
        body=body,
        meaning=MEANING,
        basis=basis,
        evidence=citations,
        status=dk.DefinitionStatus.APPROVED,
        decision_ids=(identity,),
    )
    content = meaning_digest(draft, proposed)
    return replace(
        draft,
        support=bind_support(
            draft,
            proposed,
            decisions=(
                dk.SupportDecision(
                    id=identity,
                    case_id=dk.ReviewCaseId(value="case"),
                    case_version=1,
                    actor="reviewer",
                    at=AT,
                    reason="Checked.",
                    action="accept",
                    before=None,
                    after=content,
                ),
            ),
        ),
    )
