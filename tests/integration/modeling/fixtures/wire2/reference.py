"""Hand-specified DK1-008 vectors. Run with python -I. No SDK or fixture imports."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TypeGuard

type Row = dict[str, object]
ROOT = Path(__file__).parent
TIME = "2026-01-03T10:00:00.000000Z"


@dataclass(frozen=True)
class Value:
    """One explicit wire value and its independently typed #79 digest input."""

    wire: object
    typed: object


def record(tag: str, **fields: object) -> Value:
    return Value(fields, {"record": tag, "fields": fields})


def scalar(tag: str, value: str | int) -> Value:
    return Value(value, record(tag, value=value))


def choice(tag: str, value: str) -> Value:
    return Value(value, {"enum": tag, "value": value})


def encode(value: object, *, typed: bool = False) -> bytes:
    def unpack(item: object) -> object:
        if not isinstance(item, Value):
            raise TypeError("Only declared fixture values have alternate projections")
        return item.typed if typed else item.wire

    return json.dumps(
        value,
        default=unpack,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def checksum(payload: bytes) -> str:
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def hash_of(value: object) -> str:
    return checksum(encode(value))


def selected(value: object) -> Value:
    return scalar("ContentHash", checksum(encode(value, typed=True)))


AT = Value(TIME, {"time": "2026-01-03T10:00:00+00:00"})
PROJECT = scalar("ProjectId", "shop")
AUTHOR = record(
    "AuthoredOrigin", actor="design", at=AT, reason="Define the local vocabulary", intent=True
)
TERMS = record("Terminology", labels=[], descriptions=[])
CONCEPT = record(
    "ConceptDefinition", attributes=[], keys=[], kind=choice("DefinitionKind", "concept")
)


def scope(model: str) -> Value:
    return record("ModelScope", project_id=PROJECT, model_id=scalar("ModelId", model))


@dataclass(frozen=True, slots=True, kw_only=True)
class Group:
    """Keep the original witness set and its selection in both projections."""

    witnesses: tuple[Value, ...]
    selected: bool = True

    def as_record(self) -> Value:
        """Encode the witnesses and selection flag as a single wire record."""
        return record("WitnessGroup", witnesses=self.witnesses, selected=self.selected)

    def assertion_input(self) -> tuple[bool, list[str]]:
        """Project the witness digests in the order used for reviewed meaning."""
        return self.selected, sorted(str(selected(w).wire) for w in self.witnesses)


@dataclass(frozen=True)
class Claim:
    """One manually selected assertion and its optional scoped exception."""

    origin: Value = AUTHOR
    basis: str = "hypothesis"
    evidence: tuple[Value, ...] = ()
    groups: tuple[Group, ...] = ()
    qualifications: tuple[Value, ...] = ()
    exceptions: tuple[Value, ...] = ()
    child_hashes: tuple[str, ...] = ()
    proof: tuple[Value, ...] = ()
    attempts: tuple[Row, ...] = ()


def receipt(key: str, after: Value, *, proof: tuple[Value, ...] = ()) -> Row:
    action = "confirm_statement" if proof else "accept"
    return {
        "id": scalar("DecisionId", action + "-" + key),
        "case_id": scalar("ReviewCaseId", ("confirmation-" if proof else "review-") + key),
        "case_version": 1 if proof else 2,
        "actor": "reviewer",
        "at": AT,
        "action": action,
        "reason": "Verified for this purpose",
        "before": None,
        "after": after,
        "supersedes": None,
        "confirmation_evidence": proof,
    }


DEFAULT_CLAIM = Claim()


def definition(
    key: str,
    model: str,
    *,
    body: Value = CONCEPT,
    claim: Claim = DEFAULT_CLAIM,
    replacement: str | None = None,
) -> tuple[Row, list[Row]]:
    name = key.capitalize()
    meaning = "Estimated delivery charge." if key == "estimate" else "Reviewed " + key
    identity = scalar("DefinitionId", key)
    origin = choice("DefinitionOrigin", "company")
    basis = choice("EvidenceBasis", claim.basis)
    groups = sorted(group.assertion_input() for group in claim.groups)
    limits = sorted(str(selected(q).wire) for q in claim.qualifications)
    assertion = selected((None, claim.origin, limits, groups))
    digest = selected(
        (
            key,
            name,
            meaning,
            body,
            (),
            TERMS,
            origin,
            basis,
            (),
            sorted(str(selected(e).wire) for e in claim.evidence),
            (assertion, sorted(claim.child_hashes)),
        )
    )
    receipts = [receipt(key, digest)]
    if claim.proof:
        receipts.insert(0, receipt(key, digest, proof=claim.proof))
    binding = selected(
        (
            scope(model),
            identity,
            1,
            digest,
            [record("SupportDecision", **item) for item in receipts],
        )
    )
    ids = [row["id"] for row in receipts]
    support = {
        "scope": scope(model),
        "definition_id": identity,
        "revision": 1,
        "origin": claim.origin,
        "qualifications": claim.qualifications,
        "evidence": sorted(
            (group.as_record() for group in claim.groups), key=lambda g: str(selected(g).wire)
        ),
        "exceptions": claim.exceptions,
        "content_digest": digest,
        "binding_digest": binding,
        "decision_ids": ids,
    }
    decisions = [
        dict(
            **row,
            definition_id=identity,
            revision=1,
            attempts=claim.attempts if row["action"] == "accept" else [],
        )
        for row in receipts
    ]
    if replacement:
        decisions.append(
            {
                "id": "retire-" + key,
                "case_id": "close-" + key,
                "case_version": 1,
                "actor": "reviewer",
                "at": AT,
                "action": "retire",
                "reason": "Replaced",
                "definition_id": identity,
                "revision": 2,
                "before": digest,
                "after": None,
                "supersedes": None,
                "confirmation_evidence": [],
                "attempts": [],
            }
        )
    revision: Row = {
        "id": identity,
        "scope": scope(model),
        "revision": 2 if replacement else 1,
        "name": key,
        "display_name": name,
        "meaning": meaning,
        "body": body,
        "aliases": [],
        "terminology": TERMS,
        "origin": origin,
        "basis": basis,
        "status": "retired" if replacement else "approved",
        "baseline_definition_id": None,
        "replacement_ids": [replacement] if replacement else [],
        "schema_origins": [],
        "support": support,
        "evidence": claim.evidence,
        "decision_ids": [row["id"] for row in decisions],
    }
    return revision, decisions


def seal(bundle: Row) -> None:
    """Seal a supplied test document from the field tables, including adverse variants."""
    pub = member(bundle, "publication")
    candidate = member(pub, "candidate")
    review = hash_of(
        [
            "review-v2",
            candidate["decision_summaries"],
            candidate["discovery_scopes"],
            candidate["nonblocking_questions"],
        ]
    )
    candidate["review_snapshot_hash"] = review
    digest = hash_of(
        [
            "candidate-v2",
            candidate["scope"],
            candidate["kind"],
            candidate["description"],
            candidate["reference_pack"],
            candidate["baseline"],
            candidate["dependencies"],
            candidate["content"],
            review,
        ]
    )
    candidate["content_hash"] = digest
    member(pub, "validation")["candidate_hash"] = digest
    member(bundle, "approval")["candidate_hash"] = digest
    bundle["preparation_hash"] = hash_of(["preparation-v2", pub])
    member(bundle, "approval")["preparation_hash"] = bundle["preparation_hash"]
    bundle["content_hash"] = hash_of(
        [
            "release-v2",
            bundle["id"],
            bundle["scope"],
            bundle["version"],
            bundle["preparation_hash"],
            bundle["approval"],
            bundle["published_at"],
        ]
    )


def is_row(value: object) -> TypeGuard[Row]:
    return isinstance(value, dict)


def member(row: Row, name: str) -> Row:
    data = row[name]
    if not is_row(data):
        raise TypeError(name)
    return data


def release(
    model: str,
    items: list[tuple[Row, list[Row]]],
    *,
    scopes: tuple[Row, ...] = (),
    children: tuple[Row, ...] = (),
    questions: tuple[Row, ...] = (),
) -> Row:
    context = scope(model)
    definitions = sorted((definition for definition, _ in items), key=lambda d: str(d["name"]))
    content = {
        "definitions": [d for d in definitions if d["status"] == "approved"],
        "retired_definitions": [d for d in definitions if d["status"] == "retired"],
        "reference_dispositions": [],
        "source_alignments": [],
    }
    inventory = sorted(
        (row for _, decisions in items for row in decisions), key=lambda d: encode(d["id"])
    )
    pins = [
        {"scope": d["scope"], "version": d["version"], "content_hash": d["content_hash"]}
        for d in children
    ]
    candidate = {
        "id": "candidate-" + model,
        "scope": context,
        "kind": "proposed",
        "description": "Shop model",
        "workspace_revision": 5,
        "review_snapshot_version": 4,
        "reference_pack": None,
        "baseline": None,
        "dependencies": pins,
        "dependency_bundles": children,
        "content": content,
        "decision_summaries": inventory,
        "discovery_scopes": scopes,
        "nonblocking_questions": questions,
    }
    validation = {
        "id": "report-" + model,
        "scope": context,
        "candidate_id": candidate["id"],
        "validator_fingerprint": "core-1",
        "semantic_fingerprints": [],
        "acceptance": [],
        "passed": True,
    }
    pub = {
        "id": "prepare-" + model,
        "scope": context,
        "candidate": candidate,
        "reference_pack": None,
        "validation": validation,
        "ready": True,
        "policy_fingerprint": "shop-review",
        "prepared_at": TIME,
        "requires_host_assertion": False,
        "comparison_base": None,
        "allow_reviewed_nonblocking_questions": True,
    }
    approval = {
        "id": "approval-" + model,
        "scope": context,
        "publication_id": pub["id"],
        "candidate_id": candidate["id"],
        "validation_id": validation["id"],
        "workspace_revision": 5,
        "review_snapshot_version": 4,
        "policy_fingerprint": "shop-review",
        "actor": "owner",
        "reason": "Approved",
        "approved_at": TIME,
        "version": "2026.1",
        "host_assertion": None,
    }
    bundle: Row = {
        "format": "domain-kernel.bundle",
        "schema_version": "2.0",
        "semantic_mapping_version": "1.0",
        "id": "bundle-" + model,
        "scope": context,
        "version": "2026.1",
        "publication": pub,
        "approval": approval,
        "published_at": TIME,
    }
    seal(bundle)
    return bundle


def citation(key: str, *, statement: bool = False) -> Value:
    origin = record(
        "ParsedSourceOrigin",
        provider="host",
        document_id=key,
        document_revision="1",
        captured_at=AT,
        claimed_original_digest=None,
        kind="supplied",
    )
    locator = record("ExternalLocation", key="line-1", kind="external")
    if statement:
        origin = record(
            "StatementOrigin",
            speaker=record(
                "Person", id=scalar("PersonId", "staff"), name="Staff member", role="Planner"
            ),
            recorded_by="observer",
            stated_at=AT,
            recorded_at=AT,
            context="Planning",
            form=choice("StatementForm", "summary"),
            intent=choice("StatementIntent", "assertion"),
            payload_schema_version=1,
            kind="statement",
        )
        locator = record("StatementSpan", start=0, end=4, kind="statement_span")
    source = record(
        "SourceRevision",
        project_id=PROJECT,
        source_id=scalar("SourceId", key),
        revision_id=scalar("SourceRevisionId", checksum(key.encode())),
        byte_length=len(key),
        origin=origin,
    )
    processing = record(
        "ProcessingRecord",
        source=source,
        fingerprint="plain-1",
        parser_id="plain",
        parser_version="1",
        provider_model_id=None,
        parser_options=None,
    )
    return record(
        "Evidence",
        id=scalar("EvidenceId", key),
        source=source,
        processing=processing,
        locator=locator,
    )


def estimate() -> tuple[Value, Value, str]:
    amount = record(
        "AttributeDefinition",
        id=scalar("AttributeId", "amount"),
        name="amount",
        display_name="Amount",
        value_type=record(
            "ScalarValueType", data_type=choice("DataType", "decimal"), decimal=None, kind="scalar"
        ),
        required=True,
        collection=choice("CollectionKind", "single"),
        min_items=None,
        max_items=None,
        nullability=choice("Nullability", "forbidden"),
        constraints=[],
        terminology=TERMS,
    )
    body = record(
        "ConceptDefinition", kind=choice("DefinitionKind", "concept"), attributes=[amount], keys=[]
    )
    part = choice("AttributionPart", "attribute")
    selector = record(
        "AttributionSelector",
        part=part,
        key="amount",
        attribute_id=None,
        digest=selected((choice("DefinitionKind", "concept"), part, "amount", None, amount)),
    )
    child = record(
        "AttributionException", selector=selector, origin=AUTHOR, qualifications=[], evidence=[]
    )
    return body, child, str(selected((selector, AUTHOR, (), ())).wire)


def sourced(
    key: str, *, inferred: bool, bindings: tuple[Row, ...] = (), source: str = "schedule"
) -> Claim:
    evidence = citation(source)
    meaning = "Estimated delivery charge." if key == "estimate" else "Reviewed " + key
    role = choice("WitnessRole", "inference" if inferred else "direct")
    basis = "data_inference" if inferred else "documented"
    witness = record(
        "EvidenceWitness",
        id=scalar("EvidenceId", source),
        role=role,
        citation_digest=selected((evidence, meaning, None, role)),
    )
    origin = record(
        "SourcedOrigin",
        basis=choice("EvidenceBasis", basis),
        derivation="Estimated from the schedule" if inferred else None,
        run_id=scalar("DiscoveryRunId", "charges") if bindings else None,
    )
    return Claim(
        origin=origin,
        basis=basis,
        evidence=(evidence,),
        groups=(Group(witnesses=(witness,)),),
        attempts=bindings,
    )


def charges(*, clause: str = "Excludes applicable taxes.") -> Row:
    attempt: Row = {
        "version": 3,
        "status": "partially_failed",
        "discovery_id": "schedule-draft",
        "reconciliation_id": "alignment",
        "profile": "schema",
        "strategy": "compact",
        "instructions": checksum(b"review"),
        "sources": [["schedule", checksum(b"schedule")]],
        "failure_codes": ["comparison"],
    }
    outcome = hash_of(["attempt-v2", "charges", attempt])
    tax = record(
        "Qualification",
        kind=choice("QualificationKind", "condition"),
        target=None,
        clause=clause,
        valid_from=None,
        valid_until=None,
    )

    def matter(code: str, *, excluded: bool) -> Row:
        gap = hash_of(
            ["gap-v2", "charges", 3, outcome, "estimate-proposal", "estimate", 1, code, None]
        )
        return {
            "id": gap,
            "code": code,
            "decision_id": "accept-estimate",
            "question_id": None,
            "disposition": "excluded" if excluded else "qualified",
            "reason": "The estimate is independent of the comparison."
            if excluded
            else "Retain the tax condition.",
            "excluded_proposal": "comparison" if excluded else None,
            "qualification": None if excluded else selected(tax),
        }

    gaps = sorted(
        [matter("failure.0.comparison", excluded=True), matter("condition.tax", excluded=False)],
        key=lambda g: str(g["id"]),
    )
    run: Row = {
        "run_id": "charges",
        "attempts": [attempt],
        "retained": [["estimate", 1]],
        "proposals": ["estimate-proposal"],
        "gaps": gaps,
    }
    binding: Row = {
        "run_id": "charges",
        "version": 3,
        "proposal_id": "estimate-proposal",
        "required_proposals": [],
        "gap_ids": [g["id"] for g in gaps],
        "outcome_hash": outcome,
    }
    body, child, child_hash = estimate()
    claim = replace(
        sourced("estimate", inferred=False, bindings=(binding,)),
        qualifications=(tax,),
        exceptions=(child,),
        child_hashes=(child_hash,),
    )
    return release(
        "delivery", [definition("estimate", "delivery", body=body, claim=claim)], scopes=(run,)
    )


def link(source: str, target: str | Value) -> Value:
    bounds = record("CardinalityBounds", minimum=scalar("Count", 0), maximum=scalar("Count", 1))
    return record(
        "RelationshipDefinition",
        source_concept_id=scalar("DefinitionId", source),
        target_concept_id=scalar("DefinitionId", target) if isinstance(target, str) else target,
        cardinality=record("RelationshipCardinality", incoming=bounds, outgoing=bounds),
        relation_type=None,
        kind=choice("DefinitionKind", "relationship"),
    )


def process() -> Value:
    events = [
        record(
            "Event",
            id=scalar("EventId", kind),
            name=kind,
            display_name=kind.capitalize(),
            kind=choice("EventKind", kind),
            evidence=[],
        )
        for kind in ("start", "end")
    ]
    activity = record(
        "Activity",
        id=scalar("ActivityId", "pack"),
        name="pack",
        display_name="Pack",
        role_ids=[],
        input_ids=[],
        output_ids=[],
        decision_id=None,
        evidence=[],
    )
    flows = [
        record(
            "Flow",
            id=scalar("FlowId", key),
            name=key,
            display_name=key.capitalize(),
            source_id=start,
            target_id=end,
            kind=choice("FlowKind", "normal"),
            condition_id=None,
            evidence=[],
        )
        for key, start, end in (
            ("begin", scalar("EventId", "start"), scalar("ActivityId", "pack")),
            ("finish", scalar("ActivityId", "pack"), scalar("EventId", "end")),
        )
    ]
    return record(
        "ProcessDefinition",
        activities=[activity],
        events=events,
        roles=[],
        flows=flows,
        gateways=[],
        conditions=[],
        kind=choice("DefinitionKind", "process"),
    )


def connected(child: Row) -> Row:
    model = record(
        "ModelVersion",
        scope=scope("catalogue"),
        version="2026.1",
        content_hash=scalar("ContentHash", str(child["content_hash"])),
    )
    ref = record(
        "PinnedDefinitionReference",
        model=model,
        definition_id=scalar("DefinitionId", "product"),
        definition_revision=1,
        kind="pinned_definition",
    )
    verified = Claim(
        origin=record("ConfirmedOrigin", statement=scalar("EvidenceId", "statement")),
        basis="statement",
        evidence=(citation("proof"), citation("statement", statement=True)),
        proof=(scalar("EvidenceId", "proof"),),
    )
    unit = record(
        "UnitDefinition", kind=choice("DefinitionKind", "unit"), symbol="kg", ontology_term=None
    )
    return release(
        "orders",
        [
            definition("customer", "orders", claim=verified),
            definition("order", "orders", claim=sourced("order", inferred=True)),
            definition("old-order", "orders", replacement="order"),
            definition("buy", "orders", body=link("customer", "order")),
            definition("notify", "orders", body=link("order", "customer")),
            definition("refer", "orders", body=link("customer", "customer")),
            definition("stock", "orders", body=link("order", ref)),
            definition("mass", "orders", body=unit),
            definition("fulfil", "orders", body=process()),
        ],
        children=(child,),
    )


def main() -> None:
    authored = release("catalogue", [definition("product", "catalogue")])
    fixtures = {"authored": authored, "charges": charges(), "connected": connected(authored)}
    manifest: Row = {}
    for name, bundle in fixtures.items():
        payload = encode(bundle)
        _ = (ROOT / (name + ".json")).write_bytes(payload)
        candidate = member(member(bundle, "publication"), "candidate")
        manifest[name] = {
            "payload": checksum(payload),
            "release": bundle["content_hash"],
            "preparation": bundle["preparation_hash"],
            "candidate": candidate["content_hash"],
            "review": candidate["review_snapshot_hash"],
        }
    _ = (ROOT / "hashes.json").write_bytes(encode(manifest) + b"\n")


if __name__ == "__main__":
    main()
