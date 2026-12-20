"""Inspect reviewed support from a fresh core installation."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import assert_type

import domain_kernel as dk


async def support() -> None:
    """Check the exact reviewed fields on two detached typed revisions."""
    project = await dk.Client().create_project(actor="editor", name="estimates")
    model = await project.create_model(
        actor="editor", name="pricing", kind=dk.ModelKind.PROPOSED, description="Costs."
    )
    origin = dk.AuthoredOrigin(
        actor="editor", at=datetime.now(tz=UTC), reason="Set a local convention.", intent=True
    )
    limits = (dk.Qualification(kind=dk.QualificationKind.APPLICABILITY, clause="Domestic only"),)
    proposed = dk.ProposedSupport(origin=origin, qualifications=limits)
    decisions: list[dk.DecisionId] = []
    for name, body in (("estimate", dk.ConceptDefinition()), ("fee", dk.UnitDefinition())):
        case = await model.propose_definition(
            actor="editor",
            name=name,
            meaning="Domestic freight.",
            body=body,
            reason="Capture local cost terminology.",
            support=proposed,
        )
        receipt = await model.record_decision(
            case=case, actor="reviewer", decision=dk.AcceptChanges(reason="Checked domestic scope.")
        )
        decisions.append(receipt.decision_id)
    reopened: dk.Model = await (await dk.Client().get_project(name="estimates")).get_model(
        name="pricing"
    )
    estimate = await reopened.get_concept(name="estimate")
    fee = await reopened.get_unit(name="fee")
    _ = assert_type(estimate.support, dk.DefinitionSupport | None)
    for definition, identity in zip((estimate, fee), decisions, strict=True):
        inspected = definition.support
        if (
            inspected is None
            or inspected.origin != origin
            or inspected.qualifications != limits
            or inspected.evidence
            or tuple(item.id for item in inspected.decisions) != (identity,)
            or inspected.definition_id != definition.id
            or inspected.revision != definition.revision
        ):
            raise RuntimeError("The reviewed support changed on reopening")


async def submit() -> None:
    """Stage two linked concepts and recover the same pending case."""
    project = await dk.Client().create_project(actor="editor", name="delivery")
    model: dk.Model = await project.create_model(
        actor="editor", name="charges", kind=dk.ModelKind.PROPOSED, description="Review charges."
    )
    draft = await model.draft_changes()
    _ = assert_type(draft, dk.ModelDraft)
    estimated = draft.add_concept(name="estimate", meaning="A quote.")
    final = draft.add_concept(name="final", meaning="Final charge.")
    _ = draft.add_relationship(
        name="comparison",
        meaning="Compare estimate and final.",
        source=estimated,
        target=final,
        cardinality=dk.RelationshipCardinality.many_to_many(),
    )
    draft.edit_concept(concept=draft.get_concept(concept_id=estimated), meaning="Estimated charge.")
    draft.edit_concept(concept=draft.get_concept(concept_id=estimated), meaning="Excludes tax.")
    case = await model.submit_changes(
        actor="editor", draft=draft, reason="Inspect the charges.", idempotency_key="charges"
    )
    repeated = await model.submit_changes(
        actor="editor", draft=draft, reason="Inspect the charges.", idempotency_key="charges"
    )
    if (
        case != repeated
        or case.status is not dk.CaseStatus.PENDING
        or (await model.list_definitions()).items
    ):
        raise RuntimeError("The submitted draft did not retain one pending change.")


if __name__ == "__main__":
    asyncio.run(support())
    asyncio.run(submit())
