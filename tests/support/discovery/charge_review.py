"""Controlled observations and independent expectations for review and release checks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, override

import domain_kernel as dk

if TYPE_CHECKING:
    from pathlib import Path

TAX = "Excludes applicable taxes."
PRIVATE = (
    "Private deferred endpoint",
    "Private rejection",
    "Private deferral",
    "Private supersession",
)


class ChargeGateway(dk.ModelGateway):
    """Provide one controlled comparison and interrupt automated verification."""

    supports_schema_discovery: bool = True

    def __init__(self, *, complete: bool = False) -> None:
        """Choose whether automated review returns a successful check."""
        super().__init__()
        self.complete: bool = complete

    @override
    async def generate(self, *, request: dk.ModelRequest) -> dk.ModelResponse:
        if request.provider_stage == "schema-compact-repair":
            if not self.complete:
                raise dk.InferenceError(message="The comparison check could not finish.")
            check = {
                "facet_id": 1,
                "example": (
                    "Compare estimated delivery charge excluding applicable taxes "
                    "with final delivery charge."
                ),
                "contrast": None,
                "status": "supported",
                "concepts": ["estimate", "final-charge"],
                "links": [
                    {
                        "name": "compares",
                        "source": "estimate",
                        "target": "final-charge",
                        "condition_slots": list[str](),
                    }
                ],
                "witnesses": ["E1.1"],
                "reason": "The schedule requests comparison of both charges.",
            }
            return dk.ModelResponse(
                model_id="test/charges",
                output_json=json.dumps(
                    {
                        "upsert": {"concepts": [], "relationships": [], "questions": []},
                        "drop": [],
                        "label_edits": [],
                        "label_flags": [],
                        "checks": [check],
                    }
                ),
            )
        assert request.provider_stage == "schema-compact-draft"
        fact: dict[str, object] = {
            "question_ids": ["purpose"],
            "witnesses": ["E1.1"],
            "modality": "descriptive",
            "qualifiers": [],
            "applicability": "Delivery charges.",
        }
        concepts = [
            {
                **fact,
                "name": name,
                "display_name": name.title(),
                "meaning": meaning,
                "qualifiers": [TAX] if name == "estimate" else [],
            }
            for name, meaning in (
                ("estimate", "Estimated delivery charge."),
                ("final-charge", "Final delivery charge."),
                ("insurance", "Insurance premium."),
                ("surcharge", "One-time surcharge."),
                ("freight", "Cost of shipping."),
            )
        ]
        edge = {
            **fact,
            "name": "compares",
            "display_name": "Compares",
            "meaning": "The estimate is compared with the final charge.",
            "source": "estimate",
            "target": "final-charge",
            "record_binding": None,
        }
        return dk.ModelResponse(
            model_id="test/charges",
            output_json=json.dumps(
                {
                    "concepts": concepts,
                    "relationships": [edge],
                    "questions": [],
                    "unresolved_facets": [],
                }
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ChargeReview:
    """Independent expected members and private markers for the mixed workspace."""

    model: dk.Model
    run: dk.DiscoveryResult
    cases: dict[str, dk.ReviewCase]


async def charge_review(
    path: Path, *, config: dk.ClientConfiguration | None = None
) -> ChargeReview:
    """Discover the controlled charges in a new disposable workspace."""
    workspace = dk.ClientConfiguration(base_dir=path) if config is None else config
    client = dk.Client(
        actor="owner", config=workspace.model_copy(update={"model_gateway": ChargeGateway()})
    )
    project = await client.create_project(name="delivery")
    model = await project.create_model(
        name="charges",
        kind=dk.ModelKind.OBSERVED,
        description="Compare delivery charges.",
    )
    source = await project.ingest_source(
        name="schedule",
        source=dk.Statement(
            text=(
                "Compare estimated delivery charge excluding applicable taxes "
                "with final delivery charge. Also record insurance, surcharge and freight."
            ),
            speaker=dk.Person(id=dk.PersonId(value="owner"), name="Lee", role="Owner"),
            context="Charge schedule",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )
    run = await model.discover(sources=(source.revision,))
    assert run.status is dk.RunStatus.PARTIALLY_FAILED
    cases = {
        case.definitions[0].name: case
        async for case in model.iter_review_cases(run_id=run.id, kind=dk.CaseKind.SOURCE_ALIGNMENT)
    }
    return ChargeReview(model=model, run=run, cases=cases)


async def mixed_history(workspace: ChargeReview) -> dk.ReviewCase:
    """Select one deferred endpoint and keep unrelated negative controls in history."""
    model, cases = workspace.model, workspace.cases
    for name, action in (
        ("final-charge", dk.Defer(question="Which final amount?", reason=PRIVATE[0])),
        ("insurance", dk.RejectChanges(reason=PRIVATE[1])),
        ("surcharge", dk.Defer(question="Which surcharge?", reason=PRIVATE[2])),
    ):
        pending = cases[name]
        impact = await model.preview_decision(case=pending, decision=action)
        dispositions = (
            tuple(
                dk.ImpactAssessment(
                    gap=g, disposition=dk.ScopeDisposition.DEFERRED, reason=action.reason
                )
                for run in impact.runs
                for g in run.gaps
            )
            if isinstance(action, dk.Defer)
            else ()
        )
        _ = await model.record_decision(preview=impact, assessments=dispositions)

    shipping = await model.propose_definition(
        support=dk.ProposedSupport(
            origin=dk.AuthoredOrigin(
                actor="owner", at=datetime.now(UTC), reason="Independent local name.", intent=True
            )
        ),
        name="shipping",
        meaning="Cost of shipping.",
        body=dk.ConceptDefinition(),
        reason="Independent local name.",
    )
    approval = await model.preview_decision(
        case=shipping, decision=dk.AcceptChanges(reason="Verified independently.")
    )
    assert not approval.runs
    _ = await model.record_decision(preview=approval)
    target = await model.get_definition(name="shipping")
    freight = cases["freight"]
    mapping = await model.preview_decision(
        case=freight, decision=freight.same_as(definition=target, reason=PRIVATE[3])
    )
    assessments = tuple(
        dk.ImpactAssessment(
            gap=g,
            disposition=dk.ScopeDisposition.EXCLUDED,
            excluded_proposal=cases["compares"].proposal_ids[0],
            reason=PRIVATE[3],
        )
        for run in mapping.runs
        for g in run.gaps
    )
    old = await model.record_decision(preview=mapping, assessments=assessments)
    original = await model.get_review_case(case_id=freight.id)
    correction = await model.reopen_review_case(case=original, reason="Remove the freight mapping.")
    _ = await model.record_decision(
        case=correction,
        decision=dk.Exclude(scope_text="Unrelated charges", reason="Freight is separate."),
    )
    (replacement,) = (await model.get_review_history(case_id=correction.id)).items
    assert replacement.supersedes_decision_id == old.decision_id
    return await model.get_review_case(case_id=cases["final-charge"].id)
