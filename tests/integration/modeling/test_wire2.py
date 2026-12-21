"""Controlled wire 2.0 qualification against fixed, independently prepared releases."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, TypeGuard

import pytest
from pydantic import TypeAdapter

import domain_kernel as dk
from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle, validate_bundle
from tests.integration.modeling.fixtures.wire2.reference import (
    Row,
    charges,
    checksum,
    citation,
    definition,
    encode,
    hash_of,
    is_row,
    link,
    member,
    record,
    release,
    scalar,
    seal,
    selected,
    sourced,
)
from tests.support.discovery.charge_review import PRIVATE

pytestmark = pytest.mark.integration
FIXTURES = Path(__file__).parent / "fixtures"
WIRE = FIXTURES / "wire2"


def test_authored_handoff() -> None:
    raw = (WIRE / "authored.json").read_bytes()
    trusted = dk.ContentHash(
        "sha256:b8547b13f79f29eef1985b3ce2c74d13d25dc2c353b9bd776901bb5247678664"
    )
    bundle = DomainModelBundle.deserialize(payload=raw, expected_payload_hash=trusted)
    assert validate_bundle(bundle=bundle).valid
    assert bundle.version == "2026.1"
    assert bundle.schema_version == "2.0"
    assert bundle.publication.candidate.discovery_scopes == ()
    product = bundle.get_concept(name="product")
    assert product == bundle.get_concept(concept_id=dk.DefinitionId("product"))
    assert product.support is not None
    assert isinstance(product.support.origin, dk.AuthoredOrigin)
    assert bundle.serialize() == raw
    assert dk.DomainModelBundle.deserialize(payload=raw) == bundle


@pytest.mark.parametrize("name", ["published_v1", "published_descriptive_process"])
def test_cutover_refuses_historical_bundles(name: str) -> None:
    with pytest.raises(dk.UnsupportedBundleVersionError):
        _ = DomainModelBundle.deserialize(payload=(FIXTURES / f"{name}.json").read_bytes())


def _load(name: str) -> Row:
    return TypeAdapter(Row).validate_json((WIRE / f"{name}.json").read_bytes())


def _array(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _rows(value: object) -> TypeGuard[list[Row]]:
    return _array(value) and all(is_row(item) for item in value)


def _records(row: Row, key: str) -> list[Row]:
    values = row[key]
    assert _rows(values)
    return values


def _candidate(doc: Row) -> Row:
    return member(member(doc, "publication"), "candidate")


@dataclass(frozen=True)
class _Edit:
    """A fixed edit relative to a canonical parent, applied before resealing."""

    op: Literal["remove", "append", "set"]
    location: str
    value: object

    def apply(self, doc: Row) -> None:
        *prefix, last = self.location.removeprefix("/").split("/")
        owner: object = doc
        for key in prefix:
            if _array(owner):
                owner = owner[int(key)]
            else:
                assert is_row(owner)
                owner = owner[key]
        if _array(owner):
            if self.op == "remove":
                del owner[int(last)]
            else:
                assert self.op == "set"
                owner[int(last)] = self.value
            return
        assert is_row(owner)
        if self.op == "remove":
            del owner[last]
        elif self.op == "append":
            target = owner[last]
            assert _array(target)
            target.append(self.value)
        else:
            owner[last] = self.value


@dataclass(frozen=True)
class _Refusal:
    fixture: str
    patch: tuple[_Edit, ...]
    diagnostic: str
    field: str
    payload: str


_REFUSALS = TypeAdapter(dict[str, _Refusal]).validate_json((WIRE / "refusals.json").read_bytes())


@pytest.mark.parametrize("name", _REFUSALS)
def test_resealed_corruption(name: str) -> None:
    vector = _REFUSALS[name]
    doc = _load(vector.fixture)
    for edit in vector.patch:
        edit.apply(doc)
    seal(doc)
    payload = encode(doc)
    assert checksum(payload) == vector.payload
    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(
            payload=payload, expected_payload_hash=dk.ContentHash(vector.payload)
        )
    issue = caught.value.issues[0]
    assert issue.code == vector.diagnostic
    assert issue.path == (vector.field,)
    raw = (WIRE / f"{vector.fixture}.json").read_bytes()
    assert all(text.encode() not in raw and text not in repr(issue) for text in PRIVATE)
    assert DomainModelBundle.deserialize(payload=raw).serialize() == raw


@pytest.mark.parametrize("name", ["authored", "charges", "connected"])
def test_fixed_inventory_and_independent_hashes(name: str) -> None:
    raw = (WIRE / f"{name}.json").read_bytes()
    expected = member(_load("hashes"), name)
    assert checksum(raw) == expected["payload"]
    bundle = DomainModelBundle.deserialize(
        payload=raw, expected_payload_hash=dk.ContentHash(checksum(raw))
    )
    assert bundle.serialize() == raw
    candidate = bundle.publication.candidate
    assert bundle.content_hash.value == expected["release"]
    assert bundle.preparation_hash.value == expected["preparation"]
    assert candidate.content_hash.value == expected["candidate"]
    assert candidate.review_snapshot_hash.value == expected["review"]
    assert bundle.model_version.content_hash == bundle.content_hash
    assert bundle.approval.preparation_hash == bundle.preparation_hash
    assert bundle.approval.version == bundle.version
    assert validate_bundle(bundle=bundle).valid


def test_estimate_has_its_exact_limits_and_scope() -> None:
    bundle = DomainModelBundle.deserialize(payload=(WIRE / "charges.json").read_bytes())
    (estimate,) = bundle.concepts
    assert estimate.name == "estimate"
    support = estimate.support
    assert support is not None
    assert isinstance(support.origin, dk.SourcedOrigin)
    (exception,) = support.exceptions
    assert exception.selector.key == estimate.attributes[0].id.value
    (tax,) = support.effective_qualifications(selector=exception.selector)
    assert tax.clause == "Excludes applicable taxes."
    assert support.evidence[0].witnesses[0].id == estimate.evidence[0].id
    assert estimate.evidence[0].source.source_id.value == "schedule"
    candidate = bundle.publication.candidate
    assert candidate.nonblocking_questions == ()
    (decision,) = candidate.decision_summaries
    assert decision.action == "accept"
    (scope,) = candidate.discovery_scopes
    assert scope.run_id == support.origin.run_id
    assert scope.retained == ((estimate.id, estimate.revision),)
    assert scope.attempts[0].status is dk.RunStatus.PARTIALLY_FAILED
    assert decision.id == support.decisions[0].id
    assert decision.attempts[0].version == scope.attempts[0].version
    assert {g.decision_id for g in scope.gaps} == {decision.id}
    assert {g.disposition for g in scope.gaps} == {
        dk.ScopeDisposition.QUALIFIED,
        dk.ScopeDisposition.EXCLUDED,
    }
    assert {g.excluded_proposal.value for g in scope.gaps if g.excluded_proposal} == {"comparison"}


def test_detached_history_and_attribution() -> None:
    raw = (WIRE / "connected.json").read_bytes()
    bundle = DomainModelBundle.deserialize(payload=raw)
    customer, order = bundle.concepts
    assert [customer.name, order.name] == ["customer", "order"]
    assert customer.support is not None
    assert isinstance(customer.support.origin, dk.ConfirmedOrigin)
    assert [d.action for d in customer.support.decisions] == ["confirm_statement", "accept"]
    confirmation, approval = customer.support.decisions
    assert confirmation.case_id != approval.case_id
    assert customer.support.decisions[0].confirmation_evidence == (dk.EvidenceId("proof"),)
    assert order.support is not None
    assert isinstance(order.support.origin, dk.SourcedOrigin)
    assert order.support.origin.basis is dk.EvidenceBasis.DATA_INFERENCE
    (process,) = bundle.processes
    assert process == bundle.get_process(process_id=process.id)
    assert process.activities[0].name == "pack"
    assert bundle.units[0].body.symbol == "kg"
    old = bundle.get_definition(name="old-order")
    assert old.status is dk.DefinitionStatus.RETIRED
    assert old.replacement_ids == (order.id,)
    assert old.support is not None
    assert old.support.revision + 1 == old.revision
    assert bundle.get_concept(concept_id=old.id).support == old.support
    assert bundle.get_definition(definition_id=old.id) == old
    assert bundle.serialize() == raw


def test_history_preserves_indirect_replacements() -> None:
    raw = encode(
        release(
            "catalogue",
            [
                definition("first", "catalogue", replacement="second"),
                definition("second", "catalogue", replacement="third"),
                definition("third", "catalogue"),
            ],
        )
    )

    bundle = DomainModelBundle.deserialize(payload=raw)

    first = bundle.get_concept(name="first")
    second = bundle.get_concept(concept_id=first.replacement_ids[0])
    assert second.status is dk.DefinitionStatus.RETIRED
    assert second.replacement_ids == (bundle.get_concept(name="third").id,)
    assert bundle.serialize() == raw


@pytest.mark.parametrize(
    "targets",
    [("first",), ("second",), ("third", "third"), ("connection",)],
    ids=["self", "cycle", "duplicate", "wrong-kind"],
)
def test_invalid_replacement_history_is_refused(targets: tuple[str, ...]) -> None:
    first, decisions = definition("first", "catalogue", replacement="third")
    first["replacement_ids"] = targets
    doc = release(
        "catalogue",
        [
            (first, decisions),
            definition("second", "catalogue", replacement="first"),
            definition("third", "catalogue"),
            definition("connection", "catalogue", body=link("third", "third")),
        ],
    )

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert caught.value.issues[0].code == "definition_inventory"


def test_support_keeps_reviewed_alternatives_and_their_citations() -> None:
    main = sourced("estimate", inferred=False)
    alternative = sourced("estimate", inferred=False, source="terms")
    claim = replace(
        main,
        evidence=(*main.evidence, *alternative.evidence),
        groups=(*main.groups, replace(alternative.groups[0], selected=False)),
    )
    raw = encode(release("delivery", [definition("estimate", "delivery", claim=claim)]))

    bundle = DomainModelBundle.deserialize(payload=raw)

    estimate = bundle.get_concept(name="estimate")
    assert estimate.support is not None
    assert {g.witnesses[0].id.value: g.selected for g in estimate.support.evidence} == {
        "schedule": True,
        "terms": False,
    }
    assert [citation.id.value for citation in estimate.evidence] == ["schedule", "terms"]
    assert bundle.serialize() == raw

    doc = TypeAdapter(Row).validate_json(raw)
    (item,) = _records(member(_candidate(doc), "content"), "definitions")
    for group in _records(member(item, "support"), "evidence"):
        group["selected"] = not group["selected"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as changed:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert changed.value.issues[0].code == "support_binding"


def test_relationship_direction_continuations_and_ownership() -> None:
    raw = (WIRE / "connected.json").read_bytes()
    bundle = DomainModelBundle.deserialize(payload=raw)
    customer, order = bundle.concepts
    edges = bundle.relationships
    assert [item.name for item in edges] == ["buy", "notify", "refer", "stock"]
    assert bundle.list_relationships().items == edges
    assert bundle.list_relationships(source=customer).items == (edges[0], edges[2])
    assert bundle.list_relationships(target=customer).items == edges[1:3]
    assert bundle.list_relationships(source=customer, target=order).items == edges[:1]
    assert bundle.list_relationships(source=order, target=order).items == ()
    assert bundle.list_relationships(concept=customer).items == edges[:3]
    page = bundle.list_relationships(concept=customer, limit=1)
    assert page.next_cursor is not None
    with pytest.raises(ValueError, match="cursor"):
        _ = bundle.list_relationships(source=customer, cursor=page.next_cursor)
    next_page = bundle.list_relationships(concept=customer, cursor=page.next_cursor)
    assert next_page.items == edges[1:3]
    assert next_page.next_cursor is None
    with pytest.raises(ValueError, match="cursor"):
        _ = bundle.list_relationships(cursor=dk.PageCursor("bad"))
    with pytest.raises(ValueError, match="page size"):
        _ = bundle.list_relationships(limit=0)
    with pytest.raises(dk.DefinitionKindMismatchError):
        _ = bundle.get_concept(name="mass")
    with pytest.raises(dk.DefinitionNotFoundError):
        _ = bundle.get_definition(name="missing")
    with pytest.raises(dk.StaleStateError):
        _ = bundle.list_relationships(concept=bundle.get_concept(name="old-order"))
    other = DomainModelBundle.deserialize(payload=(WIRE / "authored.json").read_bytes())
    with pytest.raises(dk.ScopeMismatchError):
        _ = bundle.list_relationships(target=other.concepts[0])
    with pytest.raises(dk.StaleStateError):
        _ = bundle.list_relationships(source=replace(customer, revision=2, support=None))
    with pytest.raises(dk.StaleStateError):
        _ = bundle.list_relationships(source=replace(customer, meaning="Other", support=None))
    with pytest.raises(ValueError, match="cursor"):
        _ = other.list_relationships(cursor=bundle.list_relationships(limit=1).next_cursor)
    assert bundle.serialize() == raw


def _new_attempt(*, version: int, subject: str) -> tuple[Row, Row]:
    record: Row = {
        "version": version,
        "status": "needs_review",
        "discovery_id": "draft-" + subject,
        "reconciliation_id": None,
        "profile": None,
        "strategy": "compact",
        "instructions": checksum(b"review"),
        "sources": [["schedule", checksum(b"schedule")]],
        "failure_codes": [],
    }
    binding: Row = {
        "run_id": "charges",
        "version": version,
        "proposal_id": "propose-" + subject,
        "required_proposals": [],
        "gap_ids": [],
        "outcome_hash": hash_of(["attempt-v2", "charges", record]),
    }
    return record, binding


def _comparison(*, include_endpoint: bool) -> Row:
    first, binding = _new_attempt(version=3, subject="estimate")
    later, proposal = _new_attempt(version=6, subject="compares")
    proposal["required_proposals"] = ["propose-estimate", "propose-final-charge"]
    estimate = definition(
        "estimate", "delivery", claim=sourced("estimate", inferred=False, bindings=(binding,))
    )
    relationship = definition(
        "compares",
        "delivery",
        body=link("estimate", "final-charge"),
        claim=sourced("compares", inferred=False, bindings=(proposal,)),
    )
    items = [estimate, relationship]
    names = ["compares", "estimate"]
    if include_endpoint:
        _, endpoint = _new_attempt(version=6, subject="compares")
        endpoint["proposal_id"] = "propose-final-charge"
        items.append(
            definition(
                "final-charge",
                "delivery",
                claim=sourced("final-charge", inferred=True, bindings=(endpoint,)),
            )
        )
        names.append("final-charge")
    scope: Row = {
        "run_id": "charges",
        "attempts": [first, later],
        "retained": [[name, 1] for name in names],
        "proposals": ["propose-" + name for name in names],
        "gaps": [],
    }
    return release("delivery", items, scopes=(scope,))


def test_subset_projection_keeps_only_the_selected_revisions_review_scope() -> None:
    doc = _load("charges")
    candidate = _candidate(doc)
    (scope,) = _records(candidate, "discovery_scopes")
    attempt, binding = _new_attempt(version=6, subject="receipt")
    gap = hash_of(
        [
            "gap-v2",
            "charges",
            6,
            binding["outcome_hash"],
            binding["proposal_id"],
            "receipt",
            1,
            "held.adjustment",
            None,
        ]
    )
    binding["gap_ids"] = [gap]
    gaps = _records(scope, "gaps")
    gaps.append(
        {
            "id": gap,
            "decision_id": "accept-receipt",
            "code": "held.adjustment",
            "question_id": None,
            "disposition": "excluded",
            "qualification": None,
            "reason": "The receipt is independent of the adjustment.",
            "excluded_proposal": "adjustment",
        }
    )
    gaps.sort(key=lambda item: str(item["id"]))
    revision, decisions = definition(
        "receipt", "delivery", claim=sourced("receipt", inferred=False, bindings=(binding,))
    )
    _records(member(candidate, "content"), "definitions").append(revision)
    _records(candidate, "decision_summaries").extend(decisions)
    _records(scope, "attempts").append(attempt)
    scope["retained"] = [["estimate", 1], ["receipt", 1]]
    scope["proposals"] = ["estimate-proposal", "propose-receipt"]
    seal(doc)
    bundle = DomainModelBundle.deserialize(payload=encode(doc))

    projection = bundle.project(
        format=dk.JsonSchemaProjectionFormat(
            base_iri=dk.Iri(value="https://example.org/delivery/"),
            root=bundle.get_concept(name="receipt"),
        )
    )

    schema = TypeAdapter(Row).validate_json(projection.schema.payload)
    (published,) = _records(member(schema, "x-domain-kernel"), "discovery_scopes")
    assert published["attempts"] == [{"version": 6, "status": "needs_review"}]
    (selected_gap,) = _records(published, "gaps")
    assert selected_gap["id"] == gap
    assert selected_gap["decision"] == "accept-receipt"
    assert b"accept-estimate" not in projection.schema.payload


def test_two_attempts_one_run_and_required_endpoint() -> None:
    raw = encode(_comparison(include_endpoint=True))
    bundle = DomainModelBundle.deserialize(payload=raw)
    (scope,) = bundle.publication.candidate.discovery_scopes
    assert [a.version for a in scope.attempts] == [3, 6]
    assert bundle.serialize() == raw
    missing = encode(_comparison(include_endpoint=False))
    with pytest.raises(dk.InvalidBundleError) as refused:
        _ = DomainModelBundle.deserialize(payload=missing)
    assert refused.value.issues[0].code == "required_proposal"
    doc = TypeAdapter(Row).validate_json(raw)
    (binding,) = _records(_records(_candidate(doc), "decision_summaries")[0], "attempts")
    binding["required_proposals"] = ["propose-estimate"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as incomplete:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert incomplete.value.issues[0].code == "required_proposal"


def test_relevant_optional_question_requires_matching_actor_and_policy() -> None:
    doc = _load("charges")
    candidate = _candidate(doc)
    (scope,) = _records(candidate, "discovery_scopes")
    decisions = _records(candidate, "decision_summaries")
    judgment = decisions[0]
    (binding,) = _records(judgment, "attempts")
    key = hash_of(
        [
            "gap-v2",
            "charges",
            3,
            binding["outcome_hash"],
            "estimate-proposal",
            "estimate",
            1,
            "question.other",
            "other",
        ]
    )
    gaps = _records(scope, "gaps")
    qualified = next(g for g in gaps if g["disposition"] == "qualified")
    gaps.append({**qualified, "code": "question.other", "question_id": "other", "id": key})
    gaps.sort(key=lambda g: str(g["id"]))
    binding["gap_ids"] = [g["id"] for g in gaps]
    decisions.append(
        {
            **judgment,
            "id": "optional",
            "action": "keep_nonblocking_question",
            "case_id": "question-case",
            "attempts": (),
        }
    )
    candidate["nonblocking_questions"] = [
        {
            "id": "other",
            "text": "Are other charges comparable?",
            "scope_text": "Only estimates are retained.",
            "rationale": judgment["reason"],
            "reviewer": judgment["actor"],
            "decision_id": "optional",
        }
    ]
    seal(doc)
    raw = encode(doc)
    assert DomainModelBundle.deserialize(payload=raw).serialize() == raw
    member(doc, "publication")["allow_reviewed_nonblocking_questions"] = False
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as refused:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert refused.value.issues[0].code == "validation_binding"


def test_nested_conflict_and_cycle_are_refused_before_releasing_any_content() -> None:
    first = release("child", [definition("old", "child")])
    second = release("child", [definition("new", "child")])
    left = release("left", [definition("a", "left")], children=(first,))
    right = release("right", [definition("b", "right")], children=(second,))
    doc = release("top", [definition("c", "top")], children=(left, right))
    with pytest.raises(dk.InvalidBundleError) as conflict:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert conflict.value.issues[0].code == "dependency_conflict"
    cycle = release("child", [definition("root", "child")], children=(left,))
    with pytest.raises(dk.InvalidBundleError) as repeated:
        _ = DomainModelBundle.deserialize(payload=encode(cycle))
    assert repeated.value.issues[0].code == "dependency_cycle"


def test_observed_authority_and_expiry() -> None:
    doc = _load("authored")
    pub = member(doc, "publication")
    pub["requires_host_assertion"] = True
    approval = member(doc, "approval")
    approval["host_assertion"] = {
        "id": "assertion",
        "revision": 1,
        "expires_at": "2026-02-01T10:00:00.000000Z",
    }
    seal(doc)
    raw = encode(doc)
    assert DomainModelBundle.deserialize(payload=raw).serialize() == raw
    member(approval, "host_assertion")["expires_at"] = doc["published_at"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as expired:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert expired.value.issues[0].code == "host_assertion"


def test_only_retained_group_members_authorize_scoped_judgments() -> None:
    doc = _load("charges")
    candidate = _candidate(doc)
    rows = _records(candidate, "decision_summaries")
    rows[0]["group_decision_id"] = "parent"
    rows.append(
        {
            "id": "parent",
            "action": "accept_changes",
            "actor": rows[0]["actor"],
            "at": rows[0]["at"],
            "case_id": "coordinated",
            "case_version": 2,
            "member_decision_ids": ["accept-estimate"],
        }
    )
    scope = _records(candidate, "discovery_scopes")[0]
    for gap in _records(scope, "gaps"):
        gap["decision_id"] = "parent"
    seal(doc)
    raw = encode(doc)
    assert DomainModelBundle.deserialize(payload=raw).serialize() == raw
    rows[-1]["member_decision_ids"] = ["accept-estimate", "private-rejection"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert caught.value.issues[0].code == "group_binding"


def test_exclusion_requires_a_proposal_even_after_resealing() -> None:
    doc = _load("charges")
    (scope,) = _records(_candidate(doc), "discovery_scopes")
    excluded = next(g for g in _records(scope, "gaps") if g["disposition"] == "excluded")
    excluded["excluded_proposal"] = None
    seal(doc)

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))

    assert caught.value.issues[0].code == "gap_disposition"


def test_qualification_and_disposition_have_distinct_digest_inputs() -> None:
    raw = (WIRE / "charges.json").read_bytes()
    base = DomainModelBundle.deserialize(payload=raw)
    revised = DomainModelBundle.deserialize(payload=encode(charges(clause="Only domestic orders.")))
    left = base.get_concept(name="estimate")
    right = revised.get_concept(name="estimate")
    assert left.body == right.body
    assert left.support is not None
    assert right.support is not None
    assert left.support.content_digest != right.support.content_digest
    assert left.support.binding_digest != right.support.binding_digest
    doc = _load("charges")
    (scope,) = _records(_candidate(doc), "discovery_scopes")
    _records(scope, "gaps")[0]["reason"] = "Outside the reviewed scope."
    seal(doc)
    explained = DomainModelBundle.deserialize(payload=encode(doc))
    assert explained.get_concept(name="estimate").support == left.support
    for changed in (revised, explained):
        candidate = changed.publication.candidate
        assert candidate.review_snapshot_hash != base.publication.candidate.review_snapshot_hash
        assert candidate.content_hash != base.publication.candidate.content_hash
        assert changed.preparation_hash != base.preparation_hash
        assert changed.content_hash != base.content_hash


def test_preparation_captures_concurrency_independently_of_meaning() -> None:
    doc = _load("authored")
    base = DomainModelBundle.deserialize(payload=encode(doc))
    _candidate(doc)["workspace_revision"] = 9
    member(doc, "approval")["workspace_revision"] = 9
    seal(doc)
    revised = DomainModelBundle.deserialize(payload=encode(doc))
    assert base.publication.candidate.content_hash == revised.publication.candidate.content_hash
    assert base.preparation_hash != revised.preparation_hash
    assert base.content_hash != revised.content_hash


def _occurrences(*, accept: bool, documented: bool = False) -> Row:
    attempt, binding = _new_attempt(version=3, subject="estimate")
    second = {**binding, "proposal_id": "second"}
    scope: Row = {
        "run_id": "charges",
        "attempts": [attempt],
        "retained": [["estimate", 1]],
        "proposals": ["propose-estimate", "second"],
        "gaps": [],
    }
    estimate = definition("estimate", "delivery")
    if accept or documented:
        estimate = definition(
            "estimate",
            "delivery",
            claim=sourced("estimate", inferred=False, bindings=(binding, second) if accept else ()),
        )
    doc = TypeAdapter(Row).validate_json(encode(release("delivery", [estimate], scopes=(scope,))))
    candidate = _candidate(doc)
    rows = _records(candidate, "decision_summaries")
    if not accept:
        rows.append(
            {
                **rows[0],
                "id": "map",
                "action": "mapped",
                "case_id": "map-case",
                "attempts": [binding, second],
            }
        )
    content = member(candidate, "content")
    content["source_alignments"] = [
        {
            "proposal_id": link["proposal_id"],
            "definition_id": "estimate",
            "definition_revision": 1,
            "disposition": "mapped",
            "decision_id": rows[-1]["id"],
            "rationale": rows[-1]["reason"],
            "context_fingerprint": "schedule",
            "evidence": [citation("schedule")],
        }
        for link in (binding, second)
    ]
    seal(doc)
    return doc


@pytest.mark.parametrize("accept", [True, False])
def test_one_decision_can_retain_multiple_occurrences(*, accept: bool) -> None:
    doc = _occurrences(accept=accept)
    raw = encode(doc)
    bundle = DomainModelBundle.deserialize(payload=raw)
    assert [a.proposal_id.value for a in bundle.content.source_alignments] == [
        "propose-estimate",
        "second",
    ]
    assert bundle.serialize() == raw
    second = _records(member(_candidate(doc), "content"), "source_alignments")[1]
    second["definition_revision"] = 2
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as stale:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert stale.value.issues[0].code == "mapping_binding"
    second["definition_revision"] = 1
    second["evidence"] = [citation("other")]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as unrelated:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert unrelated.value.issues[0].code == "scope_binding"


def test_an_occurrence_cannot_change_a_shared_citation() -> None:
    doc = TypeAdapter(Row).validate_json(encode(_occurrences(accept=False)))
    second = _records(member(_candidate(doc), "content"), "source_alignments")[1]
    (evidence,) = _records(second, "evidence")
    member(evidence, "locator")["key"] = "elsewhere"
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as changed:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert changed.value.issues[0].code == "mapping_binding"


@pytest.mark.parametrize("accept", [True, False])
def test_each_mapped_occurrence_requires_its_own_citation(*, accept: bool) -> None:
    doc = _occurrences(accept=accept)
    second = _records(member(_candidate(doc), "content"), "source_alignments")[1]
    second["evidence"] = []
    seal(doc)

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert caught.value.issues[0].code == "scope_binding"


def _reapproved_product(*, restored: bool) -> Row:
    revision, decisions = definition("product", "catalogue")
    (current,) = decisions
    support = member(revision, "support")
    prior = scalar("DecisionId", "prior")
    previous = (
        support["content_digest"]
        if restored
        else scalar("ContentHash", checksum(b"preceding meaning"))
    )
    number = 3 if restored else 2
    current.update(revision=number, supersedes=prior, before=previous)
    receipt = {
        key: value
        for key, value in current.items()
        if key not in {"definition_id", "revision", "attempts"}
    }
    support["revision"] = number
    support["binding_digest"] = selected(
        (
            revision["scope"],
            revision["id"],
            number,
            support["content_digest"],
            [record("SupportDecision", **receipt)],
        )
    )
    history: list[object] = [prior]
    if restored:
        _, retirement_history = definition("product", "catalogue", replacement="other")
        retirement = retirement_history[-1]
        decisions.append(retirement)
        history.append(retirement["id"])
    revision.update(revision=number, decision_ids=[*history, current["id"]])
    decisions.append(
        {
            **current,
            "id": prior,
            "revision": 1,
            "case_id": "original",
            "action": "prior_accept",
            "before": None,
            "after": previous,
            "reason": None,
            "supersedes": None,
        }
    )
    return release("catalogue", [(revision, decisions)])


@pytest.mark.parametrize("restored", [False, True], ids=["revision", "restoration"])
def test_prior_acceptance_retains_only_the_necessary_lineage(*, restored: bool) -> None:
    raw = encode(_reapproved_product(restored=restored))
    bundle = DomainModelBundle.deserialize(payload=raw)
    product = bundle.get_concept(name="product")
    assert product.revision == (3 if restored else 2)
    assert product.support is not None
    assert product.support.decisions[-1].supersedes == dk.DecisionId("prior")
    assert bundle.serialize() == raw
    doc = TypeAdapter(Row).validate_json(raw)
    earlier = _records(_candidate(doc), "decision_summaries")[1]
    earlier["after"] = checksum(b"different meaning")
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as changed:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert changed.value.issues[0].code == "decision_lineage"


def test_restoration_requires_the_exact_intervening_retirement() -> None:
    doc = TypeAdapter(Row).validate_json(encode(_reapproved_product(restored=True)))
    rows = _records(_candidate(doc), "decision_summaries")
    retirement = rows.pop()
    (product,) = _records(member(_candidate(doc), "content"), "definitions")
    product["decision_ids"] = ["prior", "accept-product"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as missing:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert missing.value.issues[0].code == "decision_lineage"

    rows.append({**retirement, "before": checksum(b"unrelated approval")})
    product["decision_ids"] = ["prior", "retire-product", "accept-product"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as wrong:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert wrong.value.issues[0].code == "retirement_binding"


def test_restoration_cannot_omit_the_superseded_approval_from_history() -> None:
    doc = TypeAdapter(Row).validate_json(encode(_reapproved_product(restored=True)))
    (product,) = _records(member(_candidate(doc), "content"), "definitions")
    product["decision_ids"] = ["retire-product", "accept-product"]
    seal(doc)

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert caught.value.issues[0].code == "decision_closure"


@pytest.mark.parametrize("accept", [True, False])
def test_corrected_gap_requires_an_approval_with_a_changed_witness(*, accept: bool) -> None:
    doc = _occurrences(accept=accept, documented=True)
    candidate = _candidate(doc)
    (scope,) = _records(candidate, "discovery_scopes")
    decision = _records(candidate, "decision_summaries")[-1]
    binding = _records(decision, "attempts")[0]
    code = "condition.tax"
    key = hash_of(
        [
            "gap-v2",
            "charges",
            3,
            binding["outcome_hash"],
            binding["proposal_id"],
            "estimate",
            1,
            code,
            None,
        ]
    )
    gap: Row = {
        "id": key,
        "code": code,
        "decision_id": decision["id"],
        "question_id": None,
        "disposition": "corrected",
        "reason": "Rechecked the schedule.",
        "excluded_proposal": None,
        "qualification": None,
        "prior_witnesses": ["old"],
    }
    scope["gaps"] = [gap]
    binding["gap_ids"] = [key]
    if accept:
        seal(doc)
        raw = encode(doc)
        assert DomainModelBundle.deserialize(payload=raw).serialize() == raw
        gap["prior_witnesses"] = ["schedule"]
    seal(doc)
    with pytest.raises(dk.InvalidBundleError) as refused:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert refused.value.issues[0].code == "gap_disposition"


def test_amendment_retains_the_original_failed_attempt_without_claiming_its_sources() -> None:
    original = _candidate(_load("charges"))
    (scope,) = _records(original, "discovery_scopes")
    (decision,) = _records(original, "decision_summaries")
    for gap in _records(scope, "gaps"):
        gap.update(
            disposition="corrected",
            reason="Use the amended charge schedule.",
            qualification=None,
            excluded_proposal=None,
            prior_witnesses=["schedule"],
        )
    claim = replace(
        sourced("estimate", inferred=False, source="amendment"),
        attempts=tuple(_records(decision, "attempts")),
    )
    revised = definition("estimate", "delivery", claim=claim)
    raw = encode(release("delivery", [revised], scopes=(scope,)))

    bundle = DomainModelBundle.deserialize(payload=raw)

    estimate = bundle.get_concept(name="estimate")
    assert estimate.support is not None
    assert isinstance(estimate.support.origin, dk.SourcedOrigin)
    assert estimate.support.origin.run_id is None
    assert estimate.evidence[0].source.source_id.value == "amendment"
    (retained,) = bundle.publication.candidate.discovery_scopes
    assert retained.attempts[0].status is dk.RunStatus.PARTIALLY_FAILED
    assert retained.attempts[0].sources[0][0].value == "schedule"
    assert {g.disposition for g in retained.gaps} == {dk.ScopeDisposition.CORRECTED}
    assert bundle.serialize() == raw


def test_unattributed_attempt_without_a_correction_is_refused() -> None:
    attempt, binding = _new_attempt(version=3, subject="estimate")
    scope: Row = {
        "run_id": "charges",
        "attempts": [attempt],
        "retained": [["estimate", 1]],
        "proposals": ["propose-estimate"],
        "gaps": [],
    }
    claim = replace(sourced("estimate", inferred=False), attempts=(binding,))
    doc = release("delivery", [definition("estimate", "delivery", claim=claim)], scopes=(scope,))

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert caught.value.issues[0].code == "scope_closure"


def test_support_cannot_lose_its_cited_run_and_attempt_together() -> None:
    doc = _load("charges")
    candidate = _candidate(doc)
    (approval,) = _records(candidate, "decision_summaries")
    approval["attempts"] = []
    candidate["discovery_scopes"] = []
    seal(doc)

    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=encode(doc))
    assert caught.value.issues[0].code == "scope_closure"
