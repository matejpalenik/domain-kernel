"""Exercise reviewed attribution at the installed SDK boundary."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def _model(path: Path) -> dk.Model:
    project = await dk.Client(
        actor="editor", config=dk.ClientConfiguration(base_dir=path)
    ).create_project(name="costs")
    return await project.create_model(
        name="fees", kind=dk.ModelKind.PROPOSED, description="Freight fees."
    )


async def test_existing_hypothesis_has_no_implied_authorship(tmp_path: Path) -> None:
    model = await _model(tmp_path)
    case = await model.propose_definition(
        name="fee",
        meaning="Estimated freight.",
        body=dk.ConceptDefinition(),
        reason="Propose an estimate.",
    )
    _ = await model.record_decision(
        case=case, decision=dk.AcceptChanges(reason="Inspect as hypothesis.")
    )
    inspected = await model.get_concept(name="fee")
    assert inspected.support is None


async def test_authored_support_binds_the_actual_review(tmp_path: Path) -> None:
    model = await _model(tmp_path)
    authored = dk.AuthoredOrigin(
        actor="editor", at=datetime.now(tz=UTC), reason="Local pricing rule.", intent=True
    )
    case = await model.propose_definition(
        name="fee",
        meaning="Estimated freight.",
        body=dk.ConceptDefinition(),
        reason="Propose an estimate.",
        support=dk.ProposedSupport(origin=authored),
    )
    assert case.definitions[0].support is None
    reviewer = await (
        await dk.Client(
            actor="reviewer", config=dk.ClientConfiguration(base_dir=tmp_path)
        ).get_project(name="costs")
    ).get_model(name="fees")
    receipt = await reviewer.record_decision(
        case=case, decision=dk.AcceptChanges(reason="Checked.")
    )
    inspected = await model.get_concept(name="fee")
    assert inspected.support is not None
    assert inspected.support.origin == authored
    assert inspected.support.decisions[0].id == receipt.decision_id
    assert inspected.support.decisions[0].actor == "reviewer"


_MEANING = "Estimated domestic freight excluding taxes."
_ACCEPT = dk.AcceptChanges(reason="Checked the exact passages and limitations.")
_AT = datetime(2026, 1, 1, tzinfo=UTC)
_AUTHOR = dk.AuthoredOrigin(actor="editor", at=_AT, reason="Set a local convention.", intent=True)


class _Capture:
    def __init__(self, *, payload: dk.ParsedPayload) -> None:
        self.payload: dk.ParsedPayload = payload
        self.requests: int = 0

    @asynccontextmanager
    async def open(
        self, *, origin: dk.ParsedSourceOrigin, limits: dk.ProcessingLimits
    ) -> AsyncGenerator[dk.ParsedPayload]:
        assert self.payload.origin == origin
        assert limits.max_source_bytes > 0
        self.requests += 1
        yield self.payload


async def _sources(config: dk.ClientConfiguration) -> tuple[dk.Evidence, ...]:
    origin = dk.ParsedSourceOrigin(
        provider="procurement",
        document_id="charges",
        document_revision="one",
        captured_at=_AT,
    )
    parts = [
        dk.ParsedText(text=text, locator=dk.ExternalLocation(key=key))
        for key, text in (
            ("estimate", "Estimates cover domestic freight."),
            ("tax", "Estimates exclude taxes."),
            ("contract", _MEANING),
        )
    ]
    resolver = _Capture(payload=dk.ParsedPayload(origin=origin, parts=parts))
    client = dk.Client(
        actor="editor",
        config=config,
        integrations=dk.ClientIntegrations(
            parsed_source_providers=[
                dk.ParsedSourceProvider(name=origin.provider, resolver=resolver)
            ]
        ),
    )
    project = await client.get_project(name="costs")
    source = await project.ingest_source(
        name="specification",
        source=dk.ParsedSource(origin=origin, parts=parts),
    )
    for item in source.evidence:
        assert (await project.get_evidence(evidence=item)).excerpt
    assert resolver.requests == len(parts)
    return tuple(source.evidence)


def _group(*items: dk.Evidence, selected: bool = True, meaning: str = _MEANING) -> dk.WitnessGroup:
    return dk.WitnessGroup(
        selected=selected,
        witnesses=tuple(
            dk.EvidenceWitness.cite(evidence=item, meaning=meaning, role=dk.WitnessRole.DIRECT)
            for item in items
        ),
    )


def _mixed(evidence: tuple[dk.Evidence, ...]) -> tuple[dk.ConceptDefinition, dk.ProposedSupport]:
    attribute = dk.AttributeDefinition.decimal(
        name="amount",
        constraints=(
            dk.ConstraintDefinition(
                id="round",
                language=dk.ConstraintLanguage.TEXT,
                description="Local convention.",
                expression="Two decimal places.",
            ),
        ),
    )
    body = dk.ConceptDefinition(attributes=(attribute,))
    target = dk.AttributionSelector.select(
        body=body,
        part=dk.AttributionPart.CONSTRAINT,
        key="round",
        attribute_id=attribute.id,
    )
    first, second, alternative = evidence
    return body, dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
        qualifications=(
            dk.Qualification(kind=dk.QualificationKind.CONDITION, clause="Taxes excluded"),
            dk.Qualification(kind=dk.QualificationKind.INTERVAL, valid_from=_AT),
        ),
        evidence=(_group(first, second), _group(alternative, selected=False)),
        exceptions=(dk.AttributionException(selector=target, origin=_AUTHOR),),
    )


async def test_mixed_attribution_round_trips_without_provider_or_loss(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await dk.Client(actor="editor", config=config).create_project(name="costs")
    model = await project.create_model(
        name="fees", kind=dk.ModelKind.PROPOSED, description="Costs."
    )
    citations = await _sources(config)
    body, proposal = _mixed(citations)
    case = await model.propose_definition(
        name="estimate",
        meaning=_MEANING,
        body=body,
        evidence=citations,
        support=proposal,
        reason="Review the tax treatment.",
    )
    receipt = await model.record_decision(case=case, decision=_ACCEPT, idempotency_key="once")
    reopened = await (
        await dk.Client(actor="editor", config=config).get_project(name="costs")
    ).get_model(name="fees")
    assert (
        await reopened.record_decision(case=case, decision=_ACCEPT, idempotency_key="once")
        == receipt
    )
    value = await reopened.get_concept(name="estimate")
    support = value.support
    assert support is not None
    assert support.origin == proposal.origin
    assert value.evidence == citations
    assert support.evidence == proposal.evidence
    assert support.qualifications == proposal.qualifications
    (exception,) = support.exceptions
    assert exception.origin == _AUTHOR
    assert exception.evidence == ()
    assert support.effective_qualifications(selector=exception.selector) == proposal.qualifications
    assert support.decisions[0].id == receipt.decision_id
    assert support.decisions[0].case_id == case.id
    assert (await reopened.get_definition(definition_id=value.id)).support == support
    prepared = await reopened.prepare_publication()
    release = await reopened.publish(
        publication=prepared, version="1", reason="Publish reviewed tax treatment."
    )
    detached = dk.DomainModelBundle.deserialize(payload=release.serialize())
    restored = detached.get_concept(name="estimate").support
    assert restored is not None
    assert replace(restored, evidence=support.evidence) == support
    assert {(g.selected, frozenset(g.witnesses)) for g in restored.evidence} == {
        (g.selected, frozenset(g.witnesses)) for g in support.evidence
    }
    assert (await reopened.list_versions()).items == (release.model_version,)


async def test_missing_and_mismatched_citations_do_not_reserve_the_name(tmp_path: Path) -> None:
    model = await _model(tmp_path)
    citations = await _sources(dk.ClientConfiguration(base_dir=tmp_path))
    body, proposal = _mixed(citations)
    for evidence, meaning, code in (
        (citations[1:], _MEANING, "incomplete_witness_group"),
        (citations, "An unrelated assertion.", "mismatched_support_witness"),
    ):
        with pytest.raises(ValueError, match=code):
            _ = await model.propose_definition(
                name="estimate",
                meaning=meaning,
                body=body,
                evidence=evidence,
                support=proposal,
                reason="Check citations.",
            )
    assert (await model.list_review_cases()).items == ()
    alternative = replace(proposal, evidence=(_group(citations[2]),))
    case = await model.propose_definition(
        name="estimate",
        meaning=_MEANING,
        body=body,
        evidence=citations[2:],
        support=alternative,
        reason="Use the complete specification.",
    )
    _ = await model.record_decision(case=case, decision=_ACCEPT)
    first = await model.get_concept(name="estimate")
    assert first.support is not None
    updated = await model.propose_definition_revision(
        definition_id=first.id,
        expected_revision=first.revision,
        display_name=first.display_name,
        meaning=first.meaning,
        body=first.body,
        evidence=citations,
        support=proposal,
        reason="Include the two source passages.",
    )
    _ = await model.record_decision(case=updated, decision=_ACCEPT)
    second = await model.get_concept(name="estimate")
    assert second.support is not None
    assert second.id == first.id
    assert second.revision == first.revision + 1
    assert second.support.content_digest != first.support.content_digest
    assert second.support.decisions[0].before == first.support.content_digest
    assert second.support.evidence == proposal.evidence
    assert second.support.decisions != first.support.decisions
    assert (await model.get_concept(concept_id=first.id, revision=first.revision)) == first


async def test_restore_cannot_reactivate_old_decision(tmp_path: Path) -> None:
    model = await _model(tmp_path)
    proposed = dk.ProposedSupport(origin=_AUTHOR)
    case = await model.propose_definition(
        name="estimate",
        meaning=_MEANING,
        body=dk.ConceptDefinition(),
        support=proposed,
        reason="Use the local convention.",
    )
    _ = await model.record_decision(case=case, decision=_ACCEPT)
    original = await model.get_concept(name="estimate")
    retirement = await model.propose_definition_retirement(
        definition_id=original.id,
        expected_revision=original.revision,
        reason="Withdraw.",
    )
    _ = await model.record_decision(case=retirement, decision=_ACCEPT)
    tombstone = await model.get_concept(name="estimate")
    assert tombstone.status is dk.DefinitionStatus.RETIRED
    assert tombstone.support == original.support
    unqualified = await model.propose_definition_restoration(
        definition_id=original.id,
        expected_revision=tombstone.revision,
        reason="Reuse.",
    )
    with pytest.raises(dk.InvalidDecisionError, match="fresh support"):
        _ = await model.record_decision(case=unqualified, decision=_ACCEPT)
    restore = await model.propose_definition_restoration(
        definition_id=original.id,
        expected_revision=tombstone.revision,
        reason="Reconsider.",
        support=proposed,
    )
    receipt = await model.record_decision(case=restore, decision=_ACCEPT)
    current = await model.get_concept(name="estimate")
    assert current.support is not None
    assert original.support is not None
    assert current.support.content_digest == original.support.content_digest
    assert current.support.decisions[0].id == receipt.decision_id
    assert current.support.decisions != original.support.decisions
    assert current.support.revision == current.revision
    with pytest.raises(ValueError, match="stale_support_binding"):
        _ = replace(current, support=original.support)
