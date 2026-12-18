"""Conformance across the closed modeling vocabulary and support inventory."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from importlib.util import find_spec
from zoneinfo import ZoneInfo

import pytest

import domain_kernel as dk
from domain_kernel.modeling.domain.bundle_shapes import wire_shape
from domain_kernel.modeling.domain.errors.wire_shape_error import WireShapeError
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from tests.support.modeling.attribution import (
    AT,
    AUTHOR,
    MEANING,
    approved,
    decision_body,
    evidence,
    process_body,
    witnesses,
)


def _bodies() -> tuple[dk.DefinitionBody, ...]:
    left, right = dk.DefinitionId(value="left"), dk.DefinitionId(value="right")
    return (
        dk.ConceptDefinition(),
        dk.StructuredValueDefinition(attributes=(dk.AttributeDefinition.string(name="label"),)),
        dk.UnitDefinition(symbol="km"),
        dk.ValueSetDefinition(
            membership=dk.ValueSetMembership.CLOSED,
            members=(
                dk.ValueSetMember(
                    code=dk.BusinessCode(value="net"),
                    label=dk.LabelText(value="Net"),
                    meaning=dk.MeaningText(value="Before tax."),
                ),
            ),
        ),
        dk.RelationshipDefinition(
            source_concept_id=left,
            target_concept_id=right,
            cardinality=dk.RelationshipCardinality.one_to_one(),
        ),
        dk.AcceptanceCheckDefinition(
            statement=dk.MeaningText(value="Inspect."),
            requirement=dk.CheckRequirement.ADVISORY,
            predicate=dk.ManualCriterion(),
        ),
        process_body(),
        decision_body(),
        dk.RuleDefinition(statement="Round at input."),
        dk.SemanticLinkDefinition(
            subject=dk.ModelTermReference(definition=left, entity_kind=dk.OntologyEntityKind.CLASS),
            relation=dk.SemanticRelation.SUBCLASS_OF,
            object=dk.ModelTermReference(definition=right, entity_kind=dk.OntologyEntityKind.CLASS),
        ),
    )


def _round_trip(body: dk.DefinitionBody) -> None:
    value = approved(body, dk.ProposedSupport(origin=AUTHOR))
    encoded = RecordCodec.encode(value=value)
    decoded = RecordCodec.decode(content=encoded, expected=dk.Definition)
    assert decoded == value
    assert decoded.support is not None
    assert decoded.support.definition_id == value.id
    assert decoded.support.origin == AUTHOR
    assert RecordCodec.encode(value=decoded) == encoded
    shape = wire_shape(hint=dk.Definition)
    with pytest.raises(WireShapeError):
        _ = shape.render(value)
    legacy = shape.render(replace(value, support=None))
    assert isinstance(legacy, dict)
    assert "support" not in legacy
    with pytest.raises(WireShapeError):
        _ = shape.parse({**legacy, "support": None})


def test_all_non_ontology_body_types_share_the_same_contract() -> None:
    bodies = _bodies()
    assert {body.kind for body in bodies} == set(dk.DefinitionKind) - {
        dk.DefinitionKind.ONTOLOGY_MODULE
    }
    for body in bodies:
        _round_trip(body)


def test_ontology_uses_the_same_support_without_exposing_a_second_graph() -> None:
    if find_spec("rdflib") is None:
        pytest.skip("Install the ontology extra for the formal body.")
    raw = b"<https://example.org/o> a <http://www.w3.org/2002/07/owl#Ontology> ."
    ontology = dk.load_ontology(
        document=dk.OntologyDocument(
            pin=dk.OntologyDocumentPin(
                document_iri=dk.Iri(value="https://example.org/o.ttl"),
                ontology_iri=dk.Iri(value="https://example.org/o"),
                content_hash=Hashing.hash_bytes(content=raw),
            ),
            syntax=dk.OntologySyntax.TURTLE,
            payload=raw,
        )
    )
    _round_trip(dk.OntologyModuleDefinition(ontology=ontology))


def test_author_and_inference_are_positive_choices() -> None:
    with pytest.raises(ValueError, match="intent"):
        _ = replace(AUTHOR, intent=False)
    with pytest.raises(ValueError, match="Author"):
        _ = replace(AUTHOR, actor="")
    with pytest.raises(ValueError, match="reason"):
        _ = replace(AUTHOR, reason=" ")
    with pytest.raises(ValueError, match="zone"):
        _ = replace(AUTHOR, at=AT.replace(tzinfo=None))
    with pytest.raises(ValueError, match="missing_derivation"):
        _ = dk.SourcedOrigin(basis=dk.EvidenceBasis.DATA_INFERENCE)
    with pytest.raises(ValueError, match="invalid_source_basis"):
        _ = dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, derivation="Inferred.")
    item = evidence("first")
    inferred = dk.SourcedOrigin(
        basis=dk.EvidenceBasis.DATA_INFERENCE, derivation="From relative prices."
    )
    with pytest.raises(ValueError, match="mislabeled_derivation"):
        _ = dk.ProposedSupport(origin=inferred, evidence=(witnesses(item),))
    witness = dk.EvidenceWitness.cite(evidence=item, meaning=MEANING, role=dk.WitnessRole.INFERENCE)
    proposal = dk.ProposedSupport(
        origin=inferred, evidence=(dk.WitnessGroup(witnesses=(witness,)),)
    )
    value = approved(dk.ConceptDefinition(), proposal, citations=(item,))
    assert value.basis is dk.EvidenceBasis.DATA_INFERENCE
    assert value.support is not None
    with pytest.raises(ValueError, match="missing_support_decision"):
        _ = replace(value.support, decisions=())


def test_no_cross_group_substitution_or_silent_switch() -> None:
    first, second, third = (evidence(name) for name in ("a", "b", "c"))
    origin = dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED)
    for groups in ((), (witnesses(first, selected=False),), (witnesses(first), witnesses(second))):
        with pytest.raises(ValueError, match="select_complete"):
            _ = dk.ProposedSupport(origin=origin, evidence=groups)
    support = dk.ProposedSupport(
        origin=origin, evidence=(witnesses(first, second), witnesses(third, selected=False))
    )
    with pytest.raises(ValueError, match="incomplete_witness_group"):
        _ = approved(dk.ConceptDefinition(), support, citations=(first, third))
    with pytest.raises(ValueError, match="mismatched_support_witness"):
        _ = approved(
            dk.ConceptDefinition(),
            support,
            citations=(
                replace(first, locator=dk.ExternalLocation(key="wrong")),
                second,
                third,
            ),
        )
    with pytest.raises(ValueError, match="duplicate_witness"):
        _ = witnesses(first, first)
    with pytest.raises(ValueError, match="invalid_support_inventory"):
        _ = approved(dk.ConceptDefinition(), dk.ProposedSupport(origin=AUTHOR), citations=(first,))


@pytest.mark.parametrize("restore", [False, True], ids=["revision", "restoration"])
def test_replacement_evidence_requires_support_for_the_captured_tuple(*, restore: bool) -> None:
    class FalsyEvidence(tuple[dk.Evidence, ...]):
        __slots__: tuple[str, ...] = ()

        def __bool__(self) -> bool:
            return False

    before = approved(dk.ConceptDefinition(), dk.ProposedSupport(origin=AUTHOR))
    if restore:
        retired = replace(
            before,
            status=dk.DefinitionStatus.RETIRED,
            revision=before.revision + 1,
            decision_ids=(*before.decision_ids, dk.DecisionId(value="retire")),
        )
        operation = dk.RestoreDefinition(before=retired, reason="Restore the charge.")
    else:
        content = dk.AuthoredContent(
            name=before.name, display_name="Freight charge", meaning=MEANING, body=before.body
        )
        operation = dk.ReviseDefinition(before=before, content=content, reason="Clarify the label.")
    citation = evidence("replacement")
    citations = FalsyEvidence((citation,))

    with pytest.raises(ValueError, match="Propose support with replacement evidence"):
        _ = replace(operation, evidence=citations)

    proposal = dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
        evidence=(witnesses(citation),),
    )
    supported = replace(operation, evidence=citations, proposed_support=proposal)
    assert supported.draft().evidence == (citation,)
    encoded = RecordCodec.encode(value=supported)
    assert RecordCodec.decode(content=encoded, expected=type(supported)) == supported


def test_material_qualifications_remain_explicit() -> None:
    limits = tuple(
        dk.Qualification(kind=kind, clause=kind.value)
        for kind in dk.QualificationKind
        if kind is not dk.QualificationKind.INTERVAL
    )
    proposed = dk.ProposedSupport(
        origin=AUTHOR,
        qualifications=(
            *limits,
            dk.Qualification(kind=dk.QualificationKind.INTERVAL, valid_from=AT),
        ),
    )
    value = approved(dk.ConceptDefinition(), proposed)
    assert value.support is not None
    assert value.support.qualifications == proposed.qualifications
    with pytest.raises(ValueError, match="invalid_interval"):
        _ = dk.Qualification(kind=dk.QualificationKind.INTERVAL, valid_from=AT, valid_until=AT)
    with pytest.raises(ValueError, match="stale_support_digest"):
        _ = replace(value, support=replace(value.support, qualifications=limits))


def test_fall_back_interval_is_ordered_by_instant_before_persistence() -> None:
    zone = ZoneInfo("Europe/Prague")
    first = datetime(2026, 10, 25, 2, 20, fold=0, tzinfo=zone)
    second = datetime(2026, 10, 25, 2, 10, fold=1, tzinfo=zone)
    with pytest.raises(ValueError, match="invalid_interval"):
        _ = dk.Qualification(
            kind=dk.QualificationKind.INTERVAL, valid_from=second, valid_until=first
        )
    limit = dk.Qualification(
        kind=dk.QualificationKind.INTERVAL, valid_from=first, valid_until=second
    )
    assert limit.valid_from == first.astimezone(UTC)
    assert limit.valid_until == second.astimezone(UTC)
    assert (
        RecordCodec.decode(content=RecordCodec.encode(value=limit), expected=dk.Qualification)
        == limit
    )
    with pytest.raises(ValueError, match="time_range"):
        _ = replace(AUTHOR, at=datetime.min.replace(tzinfo=timezone(timedelta(hours=1))))
