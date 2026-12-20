"""Compare real durable transitions against an independent model of expected meaning."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import domain_kernel as dk
from tests.support.modeling.attribution import AT, AUTHOR

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
_ACTIONS = ("wording", "interval", "condition", "child", "exception", "retire", "restore")


@dataclass(frozen=True)
class _Meaning:
    """Five independent material facts. Equal facts imply equal meaning across revisions."""

    inclusive: bool = False
    later: bool = False
    local: bool = True
    precise: bool = True
    exception: bool = False

    def change(self, action: str) -> _Meaning:
        return _Meaning(
            inclusive=self.inclusive ^ (action == "wording"),
            later=self.later ^ (action == "interval"),
            local=self.local ^ (action == "condition"),
            precise=self.precise ^ (action == "child"),
            exception=self.exception ^ (action == "exception"),
        )

    def inputs(self) -> tuple[str, dk.RuleDefinition, dk.ProposedSupport]:
        meaning = "Inclusive." if self.inclusive else "Exclusive."
        body = dk.RuleDefinition(
            statement="Precision policy.",
            constraints=(
                dk.ConstraintDefinition(
                    id="round",
                    language=dk.ConstraintLanguage.TEXT,
                    description="Convention.",
                    expression="cents" if self.precise else "units",
                ),
            ),
        )
        target = dk.AttributionSelector.select(
            body=body, part=dk.AttributionPart.CONSTRAINT, key="round"
        )
        child = dk.AttributionException(selector=target, origin=replace(AUTHOR, actor="treasury"))
        limits = (
            dk.Qualification(
                kind=dk.QualificationKind.INTERVAL, valid_from=AT + timedelta(days=int(self.later))
            ),
            dk.Qualification(
                kind=dk.QualificationKind.APPLICABILITY,
                clause="Domestic" if self.local else "International",
            ),
        )
        return (
            meaning,
            body,
            dk.ProposedSupport(
                origin=AUTHOR, qualifications=limits, exceptions=(child,) if self.exception else ()
            ),
        )


async def _run(path: Path, actions: list[str]) -> None:
    config = dk.ClientConfiguration(base_dir=path)
    project = await dk.Client(config=config).create_project(actor="writer", name="policy")
    model = await project.create_model(
        actor="writer", name="charges", kind=dk.ModelKind.PROPOSED, description="Rates."
    )
    meaning = _Meaning()
    history: list[dk.Definition] = []
    identities: dict[_Meaning, dk.ContentHash] = {}
    retired = False
    for action in ("create", *actions):
        if (retired and action != "restore") or (not retired and action == "restore"):
            continue
        if action in ("wording", "interval", "condition", "child", "exception"):
            meaning = meaning.change(action)
        text, body, proposal = meaning.inputs()
        case = await _propose(model, history, action, meaning)
        receipt = await model.record_decision(
            actor="checker", case=case, decision=dk.AcceptChanges(reason="Checked current facts.")
        )
        value = await model.get_definition(name="charge")
        assert value.revision == len(history) + 1
        assert value.meaning == text
        assert value.body == body
        assert value.support is not None
        assert value.support.qualifications == proposal.qualifications
        assert value.support.exceptions == proposal.exceptions
        assert (
            identities.setdefault(meaning, value.support.content_digest)
            == value.support.content_digest
        )
        assert len(set(identities.values())) == len(identities)
        retired = action == "retire"
        if retired:
            assert value.status is dk.DefinitionStatus.RETIRED
            assert value.support == history[-1].support
        else:
            assert value.status is dk.DefinitionStatus.APPROVED
            assert value.support.revision == value.revision
            assert value.support.decisions[0].id == receipt.decision_id
            if history:
                with pytest.raises(ValueError, match="stale_support_binding"):
                    _ = replace(value, support=history[-1].support)
        if history:
            assert history[0].id == value.id
            assert receipt.decision_id not in history[-1].decision_ids
        history.append(value)
    fresh = await (await dk.Client(config=config).get_project(name="policy")).get_model(
        name="charges"
    )
    assert (await fresh.get_definition_history(definition_id=history[0].id)).items == tuple(history)


async def _propose(
    model: dk.Model,
    history: list[dk.Definition],
    action: str,
    meaning: _Meaning,
) -> dk.ReviewCase:
    text, body, proposal = meaning.inputs()
    if action == "create":
        return await model.propose_definition(
            actor="writer",
            name="charge",
            meaning=text,
            body=body,
            support=proposal,
            reason="Establish.",
        )
    before = history[-1]
    if action == "retire":
        return await model.propose_definition_retirement(
            actor="writer",
            definition_id=before.id,
            expected_revision=before.revision,
            reason="Withdraw.",
        )
    if action == "restore":
        return await model.propose_definition_restoration(
            actor="writer",
            definition_id=before.id,
            expected_revision=before.revision,
            support=proposal,
            reason="Restore.",
        )
    return await model.propose_definition_revision(
        actor="writer",
        definition_id=before.id,
        expected_revision=before.revision,
        display_name=before.display_name,
        meaning=text,
        body=body,
        support=proposal,
        reason="Revise.",
    )


@settings(max_examples=20, deadline=timedelta(seconds=30))
@example(
    actions=[
        "condition",
        "interval",
        "exception",
        "child",
        "exception",
        "wording",
        "retire",
        "restore",
    ]
)
@example(actions=["wording", "wording", "retire", "restore", "retire", "restore"])
@given(actions=st.lists(st.sampled_from(_ACTIONS), min_size=1, max_size=7))
async def test_real_history_matches_independent_meaning_model(actions: list[str]) -> None:
    with TemporaryDirectory() as root:
        await _run(Path(root), actions)
