"""Independent observations of SDK-owned, provider-free capture and post-revocation checks."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import fields, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, final
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

import domain_kernel as dk
from domain_kernel.discovery.api.proposal_invocation import ProposalInvocation
from domain_kernel.discovery.application.policies.proposal_snapshot_policy import (
    ProposalSnapshotPolicy,
)
from domain_kernel.discovery.application.services.proposal_service import ProposalService
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.discovery.application.value_objects.proposal_authority import ProposalAuthority
from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from tests.support.discovery.pipeline.fixtures import QUALIFICATION, SCOPE, batch, propose
from tests.support.evidence_reader import client, ingest, prose, reading

if TYPE_CHECKING:
    from collections.abc import Callable

    from domain_kernel.discovery.application.services.read_evidence_service import (
        ReadEvidenceService,
    )
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def _owner(service: ReadEvidenceService) -> ProposalService:
    return ProposalService(scope=replace(SCOPE, manifest=service.manifest), reader=service)


def _closed(request: dk.DiscoveryInput, token: dk.IssuedWitnessId) -> dk.ProposalBatch:
    parent = request.local(key="order")
    body = dk.ConceptDefinition(
        attributes=(dk.AttributeDefinition.reference(name="parent", target=parent),)
    )
    value = propose("order", body, witness=token)
    narrowed = replace(value.citations[0], selection=dk.TextClaim(start=0, end=5, quote="Order"))
    return replace(
        batch(replace(value, citations=(narrowed,))), invocation_id=request.invocation_id
    )


def _partial(value: dk.ProposalBatch) -> dk.ProposalBatch:
    gap = dk.DiscoveryGap(
        id="vendor", question_id="q", reason="No vendor yet.", clarification="Who supplies?"
    )
    answer = replace(value.dispositions[0], status=dk.AnswerStatus.UNFINISHED, gap_ids=(gap.id,))
    return replace(value, dispositions=(answer,), gaps=(gap,), outcome=dk.ProposalOutcome.PARTIAL)


async def test_attempts_and_recovery(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    capture = await ingest(project=project, name="one", parts=prose("Order parent policy."))
    selections = (CaptureSelection(inspected=capture, role="policy"),)
    async with reading(backend=database_backend, selections=selections) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        assert {field.name for field in fields(request)} == {
            "questions",
            "purpose",
            "manifest",
            "reader",
            "limits",
            "descriptor",
            "deadline",
            "context",
        }
        token = (await request.reader.page(byte_limit=512)).entries[0].witness_id
        response = _partial(_closed(request, token))
        local = request.local(key="order")
        for stage, attempt in (("derive", "a"), ("derive", "retry"), ("review", "b")):
            offered = service.freeze(request=stage, attempt=attempt)
            assert request.local(key="order") == local
            sealed = await service.seal(
                offered=offered,
                claims=(WitnessClaim(witness_id=token),),
                result=local.value.encode(),
            )
            assert sealed.receipt.attempt == attempt
            assert sealed.receipt.request == stage
        current = service.freeze().context
        checked = await dk.ProposalValidator(service=owner).validate(batch=response)
        assert checked.batch == response
        with pytest.raises(dk.EvidenceReadError):
            _ = await request.reader.page(byte_limit=512)
    captured, receipt = owner.captured, owner.receipt
    assert captured is not None
    assert receipt is not None
    assert captured.payload
    assert b"Order parent policy." not in captured.payload
    active = ProposalAuthority(current=current, authorized=True, cancelled=False)
    with pytest.raises(dk.EvidenceReadError):
        _ = ProposalService.revalidate(
            captured=captured,
            receipt=receipt,
            scope=owner.scope,
            authority=replace(active, cancelled=True),
        )
    assert (
        ProposalService.revalidate(
            captured=captured, receipt=receipt, scope=owner.scope, authority=active
        )
        == checked
    )
    tampered = replace(current, pins=Hashing.hash_bytes(content=b"new"))
    item = response.proposals[0]
    change = replace(
        item,
        support=replace(item.support, qualifications=(replace(QUALIFICATION, clause="Exports."),)),
    )
    edited = replace(response, proposals=(change,))
    for retained, context, scope, authorized in (
        (replace(captured, payload=None), current, owner.scope, True),
        (replace(captured, payload=captured.payload + b"!"), current, owner.scope, True),
        (replace(captured, batch=edited), current, owner.scope, True),
        (captured, tampered, owner.scope, True),
        (captured, current, replace(owner.scope, purpose="New purpose."), True),
        (captured, current, owner.scope, False),
    ):
        with pytest.raises(dk.EvidenceReadError):
            _ = ProposalService.revalidate(
                captured=retained,
                receipt=receipt,
                scope=scope,
                authority=replace(active, current=context, authorized=authorized),
            )
    async with reading(backend=database_backend, selections=selections) as service:
        new = _owner(service)
        fresh = ProposalInvocation.request(owner=new)
        _ = await fresh.reader.page(byte_limit=512)
        with pytest.raises(dk.ProposalValidationError, match="unknown_witness"):
            _ = await dk.ProposalValidator(service=new).validate(batch=_closed(fresh, token))
    async with reading(backend=database_backend, selections=selections) as service:
        corrected = _owner(service)
        final = ProposalInvocation.request(owner=corrected)
        witness = (await final.reader.page(byte_limit=512)).entries[0].witness_id
        assert witness != token
        assert final.local(key="order") != local
        result = await dk.ProposalValidator(service=corrected).validate(
            batch=_closed(final, witness)
        )
        assert result.batch.outcome is dk.ProposalOutcome.COMPLETE
        assert not result.batch.gaps


@pytest.mark.parametrize("defect", ["none", "range", "reference", "authority"])
async def test_independent_mutation_observer(
    database_backend: DatabaseBackend, defect: str
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    capture = await ingest(project=project, name="one", parts=prose("Order policy."))
    statements: list[str] = []

    def observe(_connection: object, _cursor: object, statement: str, *_args: object) -> None:
        statements.append(statement.strip().split()[0].upper())

    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        token = (await request.reader.page(byte_limit=512)).entries[0].witness_id
        item = _closed(request, token).proposals[0]
        second = propose("line", dk.ConceptDefinition(), witness=token)
        if defect == "range":
            second = replace(
                second,
                citations=(
                    dk.ProposalCitation(
                        witness_id=token, selection=dk.TextClaim(start=0, end=5, quote="Other")
                    ),
                ),
            )
        if defect == "reference":
            field = dk.AttributeDefinition.reference(
                name="buyer", target=request.local(key="absent")
            )
            second = propose("line", dk.ConceptDefinition(attributes=(field,)), witness=token)
        if defect == "authority":
            object.__setattr__(second.content, "accepted", True)
        value = batch(item, second, scope=owner.scope)
        validator = dk.ProposalValidator(service=owner)
        event.listen(Engine, "before_cursor_execute", observe)
        try:
            if defect == "none":
                result = await validator.validate(batch=value)
                assert result.batch == value
                assert statements
            else:
                with pytest.raises(dk.ProposalValidationError) as error:
                    _ = await validator.validate(batch=value)
                assert error.value.issue.path[:2] == ("proposals", 1)
                assert owner.captured is None
                assert owner.receipt is None
            assert set(statements) <= {
                "SELECT",
                "SAVEPOINT",
                "RELEASE",
                "BEGIN",
                "PRAGMA",
                "SHOW",
                "SET",
            }
        finally:
            event.remove(Engine, "before_cursor_execute", observe)
        with pytest.raises(dk.EvidenceReadError):
            _ = await request.reader.page(byte_limit=512)


def _relationship(
    request: dk.DiscoveryInput, entries: tuple[dk.EvidenceEntry, ...], fault: str
) -> dk.ProposalBatch:
    table, policy, join = (e.witness_id for e in entries)
    source, target = request.local(key="order"), request.local(key="vendor")
    body = dk.RelationshipDefinition(
        source_concept_id=source,
        target_concept_id=target,
        cardinality=dk.RelationshipCardinality.many_to_one(),
    )
    record = dk.RecordClaim(
        source_id=target if fault == "role" else source,
        target_id=target,
        anchor=dk.CellClaim(row=1, column=1, value=1),
        source=dk.CellClaim(row=1, column=2, value="A"),
        target=dk.CellClaim(row=2 if fault == "row" else 1, column=3, value="B"),
        join=join,
    )
    relationship = propose("supplier", body, witness=policy)
    group = dk.ProposalGroup(witnesses=(table, policy, join))
    support = replace(relationship.support, groups=(group,))
    link = dk.TextClaim(
        start=1 if fault == "join" else 0,
        end=2 if fault == "join" else 1,
        quote="C" if fault == "join" else "B",
    )
    citations = (
        dk.ProposalCitation(witness_id=table, selection=None if fault == "missing" else record),
        dk.ProposalCitation(witness_id=policy),
        dk.ProposalCitation(witness_id=join, selection=link),
    )
    relationship = replace(relationship, support=support, citations=citations)
    return replace(
        batch(
            relationship,
            propose("order", dk.ConceptDefinition(), witness=policy),
            propose("vendor", dk.ConceptDefinition(), witness=policy),
        ),
        invocation_id=request.invocation_id,
    )


@pytest.mark.parametrize("fault", ["none", "row", "role", "join", "missing"])
async def test_record_group_and_join(database_backend: DatabaseBackend, fault: str) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    table = dk.ParsedTable(
        name="orders",
        columns=("ID", "source", "target"),
        rows=((1, "A", "B"), (2, "D", "B")),
        locator=dk.CellRange(sheet="rates", cells="A1:C3"),
    )
    capture = await ingest(
        project=project, name="one", parts=(table, *prose("Each order has a supplier.", "BC"))
    )
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        entries = (await request.reader.page(byte_limit=4096)).entries
        assert entries[0].part == table
        value = _relationship(request, entries, fault)
        validator = dk.ProposalValidator(service=owner)
        if fault == "none":
            checked = await validator.validate(batch=value)
            assert checked.batch == value
        else:
            with pytest.raises(dk.ProposalValidationError) as error:
                _ = await validator.validate(batch=value)
            assert error.value.issue.path[:2] == ("proposals", 0)


_FIRST = datetime(2026, 10, 25, 2, 30, tzinfo=ZoneInfo("Europe/Prague"), fold=0)


@pytest.mark.parametrize(
    ("target", "key", "matches"),
    [
        (_FIRST, _FIRST.replace(fold=1), False),
        (_FIRST, _FIRST.astimezone(UTC), True),
        (-0.0, 0.0, False),
        (1, True, False),
    ],
)
async def test_canonical_record_join(
    database_backend: DatabaseBackend,
    *,
    target: datetime | float,
    key: datetime | float | bool,
    matches: bool,
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="orders")
    orders = dk.ParsedTable(
        name="orders",
        columns=("ID", "source", "target"),
        rows=((1, "A", target),),
        locator=dk.CellRange(sheet="orders", cells="A1:C2"),
    )
    lookup = dk.ParsedTable(
        name="lookup",
        columns=("key",),
        rows=((key,),),
        locator=dk.CellRange(sheet="vendors", cells="A1:A2"),
    )
    capture = await ingest(
        project=project, name="one", parts=(orders, lookup, *prose("Each order has a supplier."))
    )
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        entries = (await request.reader.page(byte_limit=4096)).entries
        tables = {e.part.name: e for e in entries if isinstance(e.part, dk.ParsedTable)}
        policy = next(e for e in entries if isinstance(e.part, dk.ParsedText))
        value = _relationship(request, (tables["orders"], policy, tables["lookup"]), "none")
        relation, *others = value.proposals
        row, prose_citation, link = relation.citations
        assert isinstance(row.selection, dk.RecordClaim)
        record = replace(row.selection, target=dk.CellClaim(row=1, column=3, value=target))
        citations = (
            replace(row, selection=record),
            prose_citation,
            replace(link, selection=dk.CellClaim(row=1, column=1, value=key)),
        )
        response = replace(value, proposals=(replace(relation, citations=citations), *others))
        validator = dk.ProposalValidator(service=owner)
        if not matches:
            with pytest.raises(dk.ProposalValidationError, match="record_join"):
                _ = await validator.validate(batch=response)
            assert owner.captured is None
            assert owner.receipt is None
            return
        checked = await validator.validate(batch=response)
        assert owner.captured is not None
        assert owner.receipt is not None
        encoded = RecordCodec.encode(value=checked.batch)
        restored = RecordCodec.decode(content=encoded, expected=dk.ProposalBatch)
        replay = ProposalService.revalidate(
            scope=owner.scope,
            captured=replace(owner.captured, batch=restored),
            receipt=owner.receipt,
            authority=ProposalAuthority(
                current=owner.receipt.context, authorized=True, cancelled=False
            ),
        )
        assert RecordCodec.encode(value=replay.batch) == encoded
        assert replay.support == checked.support


@pytest.mark.parametrize(
    ("case", "refusal"),
    [
        ("complete", None),
        ("missing", "observed_restriction"),
        ("sample", "observed_restriction"),
        ("stale", "stale_support_target"),
        ("lookup_only", "observed_restriction"),
    ],
)
async def test_independently_supported_bounds(
    database_backend: DatabaseBackend, case: str, refusal: str | None
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="orders")
    table = dk.ParsedTable(
        name="orders",
        columns=("ID", "source", "target"),
        rows=((1, "A", "B"),),
        locator=dk.CellRange(sheet="orders", cells="A1:C2"),
    )
    text = "An order can have zero or one supplier. A supplier can have zero or more orders."
    capture = await ingest(project=project, name="one", parts=(table, *prose(text, "BC")))
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        entries = (await request.reader.page(byte_limit=4096)).entries
        value = _relationship(request, entries, "none")
        relation, *others = value.proposals
        row, policy, key = relation.citations
        observed = dk.ProposalGroup(witnesses=(row.witness_id, key.witness_id))
        documented = dk.ProposalGroup(witnesses=(policy.witness_id,))
        groups = (observed,)
        if case == "lookup_only":
            groups += (dk.ProposalGroup(witnesses=(key.witness_id,), selected=False),)
        parent = replace(
            relation.support,
            origin=dk.SourcedOrigin(
                basis=dk.EvidenceBasis.DATA_INFERENCE, derivation="Order A names supplier B."
            ),
            groups=groups,
        )
        children = [
            replace(
                relation.support,
                selector=dk.AttributionSelector.select(
                    body=relation.content.body, part=part, key=k
                ),
                groups=(documented,),
            )
            for part in (dk.AttributionPart.OUTGOING, dk.AttributionPart.INCOMING)
            for k in ("minimum", "maximum")
        ]
        if case == "missing":
            _ = children.pop()
        elif case == "sample":
            children[-1] = replace(children[-1], groups=(observed,))
        elif case == "stale":
            selector = children[-1].selector
            assert selector is not None
            children[-1] = replace(
                children[-1], selector=replace(selector, digest=Hashing.hash_bytes(content=b"old"))
            )
        item = replace(relation, support=parent, exceptions=tuple(children))
        response = replace(value, proposals=(item, *others))
        validator = dk.ProposalValidator(service=owner)
        if refusal:
            with pytest.raises(dk.ProposalValidationError) as error:
                _ = await validator.validate(batch=response)
            assert error.value.issue.code == refusal
            assert owner.captured is None
            assert owner.receipt is None
            return
        support = (await validator.validate(batch=response)).support[0]
        assert [x.selector for x in support.exceptions] == [x.selector for x in children]
        assert [w.id for w in support.evidence[0].witnesses] == [
            entries[0].evidence_id,
            entries[2].evidence_id,
        ]
        for child in support.exceptions:
            assert child.evidence[0].witnesses[0].id == entries[1].evidence_id


@pytest.mark.parametrize(
    "fault",
    ["split", "sample", "null", "text_record", "unbound_table", "selected_first", "selected_last"],
)
async def test_records_cannot_supply_their_own_restrictions(
    database_backend: DatabaseBackend, fault: str
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    table = dk.ParsedTable(
        name="orders",
        columns=("ID", "source", "target"),
        rows=((1, "A", "B"), (2, "D", None)),
        locator=dk.CellRange(sheet="rates", cells="A1:C3"),
    )
    capture = await ingest(
        project=project,
        name="one",
        parts=(table, *prose("Each order has a supplier.", "BC", "# Order 1\nSource A\nTarget B")),
    )
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        entries = (await request.reader.page(byte_limit=4096)).entries
        original = _relationship(request, entries[:3], "none")
        relation = original.proposals[0]
        record, policy, join = relation.citations
        row = record.selection
        assert isinstance(row, dk.RecordClaim)
        citations = relation.citations
        groups = relation.support.groups
        if fault in ("selected_first", "selected_last"):
            lookup = dk.ProposalGroup(witnesses=(join.witness_id,))
            complete = replace(groups[0], selected=False)
            groups = (lookup, complete) if fault == "selected_first" else (complete, lookup)
        elif fault == "split":
            groups = (
                dk.ProposalGroup(
                    witnesses=(record.witness_id, policy.witness_id),
                    qualifying=(record.witness_id,),
                ),
                dk.ProposalGroup(witnesses=(policy.witness_id, join.witness_id), selected=False),
            )
        elif fault == "sample":
            groups = (dk.ProposalGroup(witnesses=(record.witness_id, join.witness_id)),)
            citations = (record, join)
        elif fault == "null":
            row = replace(
                row,
                anchor=dk.CellClaim(row=2, column=1, value=2),
                source=dk.CellClaim(row=2, column=2, value="D"),
                target=dk.CellClaim(row=2, column=3, value=None),
                join=None,
            )
            citations = (replace(record, selection=row), policy)
            groups = (dk.ProposalGroup(witnesses=(record.witness_id, policy.witness_id)),)
        elif fault == "text_record":
            token = entries[-1].witness_id
            row = replace(
                row,
                anchor=dk.TextClaim(start=0, end=9, quote="# Order 1"),
                source=dk.TextClaim(start=17, end=18, quote="A"),
                target=dk.TextClaim(start=26, end=27, quote="B"),
                join=None,
            )
            citations = (dk.ProposalCitation(witness_id=token, selection=row),)
            groups = (dk.ProposalGroup(witnesses=(token,)),)
        else:
            citations = (replace(record, selection=None), policy)
            groups = (
                dk.ProposalGroup(
                    witnesses=(record.witness_id, policy.witness_id),
                    qualifying=(record.witness_id,),
                ),
            )
        revised = replace(
            relation, citations=citations, support=replace(relation.support, groups=groups)
        )
        with pytest.raises(dk.ProposalValidationError) as error:
            _ = await dk.ProposalValidator(service=owner).validate(
                batch=replace(original, proposals=(revised, *original.proposals[1:]))
            )
        assert error.value.issue.path == ("proposals", 0, "support")


async def test_child_restrictions_use_the_selected_field(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    table = dk.ParsedTable(
        name="orders",
        columns=("number", "notes"),
        rows=(("1", "initial"),),
        locator=dk.CellRange(sheet="rates", cells="A1:B2"),
    )
    capture = await ingest(
        project=project, name="one", parts=(table, *prose("Order numbers are unique."))
    )
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        sample, policy = (
            e.witness_id for e in (await request.reader.page(byte_limit=4096)).entries
        )
        number = dk.AttributeDefinition.string(name="number", required=True)
        notes = dk.AttributeDefinition.string(name="notes")
        concept = dk.ConceptDefinition(
            attributes=(number, notes),
            keys=(dk.KeyDefinition(name="key", attributes=(number.id,)),),
        )
        item = propose("order", concept, witness=policy)
        selector = dk.AttributionSelector.select(
            body=concept, part=dk.AttributionPart.ATTRIBUTE, key=notes.id.value
        )
        uncertain = dk.Qualification(kind=dk.QualificationKind.UNCERTAINTY, clause="One example.")
        child = dk.ProposalAssertion(
            selector=selector,
            origin=dk.SourcedOrigin(
                basis=dk.EvidenceBasis.DATA_INFERENCE, derivation="Observed note column."
            ),
            groups=(dk.ProposalGroup(witnesses=(sample,)),),
            qualifications=(uncertain,),
        )
        revised = replace(
            item,
            exceptions=(child,),
            citations=(*item.citations, dk.ProposalCitation(witness_id=sample)),
        )
        result = await dk.ProposalValidator(service=owner).validate(
            batch=batch(revised, scope=owner.scope)
        )
        assert result.support[0].exceptions[0].qualifications == (uncertain,)


@final
class _WorkerGate:
    """Hold one synchronous operation until the event loop observes revocation."""

    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.thread = threading.get_ident()
        self.entered = asyncio.Event()
        self.release = threading.Event()
        self.finished = threading.Event()

    def hold[T](self, work: Callable[[], T]) -> T:
        _ = self.loop.call_soon_threadsafe(self.entered.set)
        try:
            # Leave a synchronous regression observable without deadlocking the test.
            if threading.get_ident() != self.thread:
                assert self.release.wait(timeout=10)
            return work()
        finally:
            self.finished.set()

    async def verify(
        self,
        *,
        owner: ProposalService,
        request: dk.DiscoveryInput,
        response: dk.ProposalBatch,
        cancel: bool,
    ) -> None:
        issued = owner.reader.usage
        validator = dk.ProposalValidator(service=owner)
        task = asyncio.create_task(validator.validate(batch=response))
        try:
            _ = await asyncio.wait_for(self.entered.wait(), timeout=10)
            assert not self.finished.is_set()
            assert not task.done()
            with pytest.raises(dk.EvidenceReadError) as error:
                _ = await request.reader.page(byte_limit=512)
            assert error.value.reason is dk.EvidenceReadReason.INVOCATION_REVOKED
            with pytest.raises(dk.EvidenceReadError):
                _ = await validator.validate(batch=response)
            assert owner.reader.usage == issued
            if cancel:
                for _ in range(2):
                    assert task.cancel()
                    await asyncio.sleep(0)
                    assert not task.done()
        finally:
            self.release.set()
            _ = await asyncio.gather(task, return_exceptions=True)
        if cancel:
            with pytest.raises(asyncio.CancelledError):
                _ = await task
            assert owner.captured is None
            assert owner.receipt is None
        else:
            result = await task
            assert result.batch == response
            assert result.unsupported[0].code == "unqualified_obligation"
            assert owner.captured is not None
            assert owner.receipt is not None
        assert self.finished.is_set()


@pytest.mark.parametrize("cancel", [False, True])
@pytest.mark.parametrize("stage", ["snapshot", "shacl"])
async def test_validation_yields_and_drains(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch, stage: str, *, cancel: bool
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    capture = await ingest(project=project, name="policy", parts=prose("Review each order."))
    gate = _WorkerGate()
    snapshot = ProposalSnapshotPolicy.snapshot
    encode = RecordCodec.encode
    encoding_threads: list[int] = []

    def observe(*, value: object, root_type: type[object] | None = None) -> bytes:
        encoded = encode(value=value, root_type=root_type)
        match value:
            case dk.ProposalBatch() | (dk.ContentHash(), dk.ProposalBatch()):
                encoding_threads.append(threading.get_ident())
            case _:
                pass
        return encoded

    def pause(policy: ProposalSnapshotPolicy, *, batch: dk.ProposalBatch) -> dk.ProposalBatch:
        if batch is response:
            return gate.hold(lambda: snapshot(policy, batch=batch))
        return snapshot(policy, batch=batch)

    def parse(*, document: dk.OntologyDocument, limits: dk.OntologyLimits) -> dk.OntologyClosure:
        return gate.hold(lambda: dk.load_ontology(document=document, limits=limits))

    if stage == "snapshot":
        monkeypatch.setattr(ProposalSnapshotPolicy, "snapshot", pause)
    else:
        monkeypatch.setattr(
            "domain_kernel.discovery.application.policies.proposal_constraint_policy.load_ontology",
            parse,
        )
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        token = (await request.reader.page(byte_limit=512)).entries[0].witness_id
        shape = dk.ConstraintDefinition(
            id="orders",
            description="Check the order shape.",
            language=dk.ConstraintLanguage.SHACL,
            expression="@prefix sh: <http://www.w3.org/ns/shacl#> . <urn:order> a sh:NodeShape .",
        )
        rule = dk.RuleDefinition(statement="Review each order.", constraints=(shape,))
        response = batch(propose("review", rule, witness=token), scope=owner.scope)
        monkeypatch.setattr(RecordCodec, "encode", staticmethod(observe))
        await gate.verify(owner=owner, request=request, response=response, cancel=cancel)
        assert encoding_threads
        assert gate.thread not in encoding_threads


@pytest.mark.parametrize(
    ("case", "refusal"),
    [
        ("field", None),
        ("structured", None),
        ("keyed", None),
        ("missing_field", "observed_restriction"),
        ("missing_key", "observed_restriction"),
        ("sample_key", "observed_restriction"),
        ("sibling", "observed_restriction"),
        ("bounded_sibling", "observed_restriction"),
        ("stale", "stale_support_target"),
    ],
)
async def test_sampled_parent_with_documented_restrictions(
    database_backend: DatabaseBackend, case: str, refusal: str | None
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="orders")
    table = dk.ParsedTable(
        name="orders",
        columns=("number", "notes"),
        rows=(("1", "initial"),),
        locator=dk.CellRange(sheet="orders", cells="A1:B2"),
    )
    capture = await ingest(
        project=project, name="one", parts=(table, *prose("Order numbers are required and unique."))
    )
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture, role="policy"),)
    ) as service:
        owner = _owner(service)
        request = ProposalInvocation.request(owner=owner)
        sample, policy = (await request.reader.page(byte_limit=4096)).entries
        number = dk.AttributeDefinition.string(name="number", required=True)
        notes = dk.AttributeDefinition.string(
            name="notes",
            required=case == "sibling",
            collection=dk.CollectionKind.LIST
            if case == "bounded_sibling"
            else dk.CollectionKind.SINGLE,
            max_items=dk.Count(value=2) if case == "bounded_sibling" else None,
        )
        key = dk.KeyDefinition(name="identity", attributes=(number.id,))
        keyed = case in ("keyed", "missing_field", "missing_key", "sample_key")
        body = (
            dk.StructuredValueDefinition(attributes=(number, notes))
            if case == "structured"
            else dk.ConceptDefinition(attributes=(number, notes), keys=(key,) if keyed else ())
        )
        item = propose("order", body, witness=sample.witness_id)
        parent = replace(
            item.support,
            origin=dk.SourcedOrigin(
                basis=dk.EvidenceBasis.DATA_INFERENCE, derivation="Observed order columns."
            ),
        )
        field = dk.AttributionSelector.select(
            body=body, part=dk.AttributionPart.ATTRIBUTE, key=number.id.value
        )
        if case == "stale":
            field = replace(field, digest=Hashing.hash_bytes(content=b"older field"))
        children = [] if case == "missing_field" else [field]
        if keyed and case != "missing_key":
            children.append(
                dk.AttributionSelector.select(
                    body=body, part=dk.AttributionPart.KEY, key=key.id.value
                )
            )
        documented = dk.ProposalGroup(witnesses=(policy.witness_id,))
        exceptions = tuple(
            dk.ProposalAssertion(
                selector=selector,
                origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
                groups=parent.groups
                if case == "sample_key" and selector.part is dk.AttributionPart.KEY
                else (documented,),
                qualifications=(),
            )
            for selector in children
        )
        proposal = replace(
            item,
            support=parent,
            exceptions=exceptions,
            citations=(*item.citations, dk.ProposalCitation(witness_id=policy.witness_id)),
        )
        value = batch(proposal, scope=owner.scope)
        validator = dk.ProposalValidator(service=owner)
        if refusal is not None:
            with pytest.raises(dk.ProposalValidationError) as error:
                _ = await validator.validate(batch=value)
            assert error.value.issue.code == refusal
            assert owner.captured is None
            assert owner.receipt is None
            return
        result = await validator.validate(batch=value)
        assert result.batch == value
        support = result.support[0]
        assert support.evidence[0].witnesses[0].id == sample.evidence_id
        assert [child.selector for child in support.exceptions] == children
        for child in support.exceptions:
            assert child.evidence[0].witnesses[0].id == policy.evidence_id
