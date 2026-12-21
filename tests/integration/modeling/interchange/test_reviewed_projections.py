"""Cross-profile controls on the same inspected wire 2.0 publication."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from itertools import product
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel.modeling.domain.portable_json import read_portable_object
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_BASE = dk.Iri(value="https://example.org/dispatch/")
_ACTOR = "publisher-4189"
_REASON = "Release-approved-7521"


class _Permission:
    """The host permits only the initial release at this base."""

    def permits(self, *, model: dk.ModelVersion, format: dk.ProjectionFormat) -> bool:  # noqa: A002 - SDK protocol.
        return model.version == "first" and format.base_iri == _BASE


async def _publish(path: Path, *, reason: str = _REASON) -> tuple[dk.Model, dk.DomainModelBundle]:
    project = await dk.Client(
        actor=_ACTOR,
        config=dk.ClientConfiguration(base_dir=path),
        integrations=dk.ClientIntegrations(projection_authority=_Permission()),
    ).create_project(name="dispatch")
    model = await project.create_model(
        name="orders", kind=dk.ModelKind.OBSERVED, description="Supplier orders."
    )
    builder = dk.DomainModelBuilder(authorship=AUTHOR, model_info=model.info)
    _ = builder.add_concept(name="note", meaning="An unconstrained delivery note.")
    supplier = builder.add_concept(name="supplier", meaning="A seller.")
    code = dk.AttributeDefinition.string(name="code", required=True)
    order = builder.add_concept(
        name="order",
        meaning="An order from one supplier.",
        attributes=[
            code,
            dk.AttributeDefinition.string(
                name="labels",
                required=True,
                collection=dk.CollectionKind.SET,
                min_items=dk.Count(value=1),
                max_items=dk.Count(value=2),
            ),
        ],
        keys=[dk.KeyDefinition(name="order-key", attributes=[code.id])],
    )
    _ = builder.add_relationship(
        name="supplies",
        meaning="A supplier supplies orders.",
        source=supplier,
        target=order,
        cardinality=dk.RelationshipCardinality.many_to_many(),
    )
    plan = builder.build_change_plan(reason="Inspect the dispatch contract.")
    case = await model.propose_change_plan(plan=plan)
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason=plan.reason))
    return model, await model.publish(
        publication=await model.prepare_publication(), version="first", reason=reason
    )


def _formats(
    bundle: dk.DomainModelBundle, disclosure: dk.ProjectionDisclosure
) -> tuple[dk.ProjectionFormat, ...]:
    return (
        dk.JsonSchemaProjectionFormat(
            base_iri=_BASE, root=bundle.get_concept(name="order"), disclosure=disclosure
        ),
        dk.RdfProjectionFormat(base_iri=_BASE, disclosure=disclosure),
        dk.LinkmlProjectionFormat(
            base_iri=_BASE, syntax=dk.LinkmlSyntax.JSON, disclosure=disclosure
        ),
    )


def _distribution(result: dk.Projection) -> bytes:
    if isinstance(result, dk.RdfProjection):
        return b"\n".join(
            [
                result.manifest,
                *(
                    item.payload + item.suggested_filename.encode() + item.graph_iri.value.encode()
                    for item in result.documents
                ),
            ]
        )
    return result.schema.payload


async def _check_receiver(*, result: dk.Projection, bundle: dk.DomainModelBundle) -> None:
    """Check a transfer against the fixture's order key and directed supplier endpoints."""
    payload = result.manifest if isinstance(result, dk.RdfProjection) else result.schema.payload
    _ = await asyncio.to_thread(
        subprocess.run,
        [
            sys.executable,
            "-I",
            "-c",
            """
from hashlib import sha256
import json, sys

assessment, supplier, order, note = sys.argv[1:]
file = json.load(sys.stdin)
if "annotations" in file:
    report = json.loads(file["annotations"]["dk:projection"])
else:
    report = file.get("x-domain-kernel",file)
key = "consumer_obligations" if "x-domain-kernel" in file else "obligations"
def trusted(data):
    fields = {k:v for k,v in data.items() if k != "metadata_hash"}
    raw = json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()
    return (
        data.get("assessment") == assessment
        and data.get("metadata_hash") == "sha256:"+sha256(raw).hexdigest()
        and isinstance(data.get(key),list)
        and all(d["check"] in {"key_enforcement", "relationship_enforcement",
                               "collection_semantics"} and d["member"] and d["parameters"]
                and d["owner"] in data["selected"] and d["owner"]["model"] == d["scope"]
                for d in data[key])
    )

assert not trusted({k:v for k,v in report.items() if k != key})
assert not trusted({**report, key:[{"check":"unknown"}]})
assert not trusted({**report, "assessment":"different"})
assert trusted(report)
if [pin["definition_id"] for pin in report["selected"]] == [note]:
    assert report[key] == []
else:
    assert not trusted({**report, key:[]})
    checks = {d["check"]:d for d in report[key]}
    unique = checks["key_enforcement"]
    assert unique["owner"]["definition_id"] == order
    assert [a["name"] for a in unique["parameters"]["attributes"]] == ["code"]
    relation = checks["relationship_enforcement"]["parameters"]
    assert relation["source"]["definition_id"] == supplier
    assert relation["target"]["definition_id"] == order
    assert relation["direction"] == "source_to_target"
    assert "outgoing" in relation["bounds"] and "incoming" in relation["bounds"]
""",
            result.assessment.content_hash.value,
            bundle.get_concept(name="supplier").id.value,
            bundle.get_concept(name="order").id.value,
            bundle.get_concept(name="note").id.value,
        ],
        input=payload,
        check=True,
        timeout=15,
    )


async def test_disclosure_requires_exact_permission_and_preserves_the_release(
    tmp_path: Path,
) -> None:
    pytest.importorskip("rdflib")
    pytest.importorskip("linkml_runtime")
    model, bundle = await _publish(tmp_path)
    canonical = bundle.serialize()
    authority = _Permission()
    observed: set[dk.ContentHash] = set()
    for actor, reason in product((False, True), repeat=2):
        fields = dk.ProjectionDisclosure(publisher=actor, approval_reason=reason)
        for selection in _formats(bundle, fields):
            if actor or reason:
                with pytest.raises(dk.AuthorizationError):
                    _ = bundle.project(format=selection)
                with pytest.raises(dk.AuthorizationError):
                    _ = bundle.assess_projection(format=selection)
            report = bundle.assess_projection(format=selection, authority=authority)
            result = bundle.project(format=selection, authority=authority)
            assert result.assessment == report
            assert report.selected
            assert report.content_hash not in observed
            observed.add(report.content_hash)
            assert ("publisher" in report.omissions) != actor
            assert ("approval_reason" in report.omissions) != reason
            if not actor and not reason:
                await _check_receiver(result=result, bundle=bundle)
            data = _distribution(result)
            assert (_ACTOR.encode() in data) == actor
            assert (_REASON.encode() in data) == reason
            assert report.content_hash.value.encode() in data
            assert bundle.content_hash.value.encode() in data
            assert bundle.serialize() == canonical
    note = bundle.project(
        format=dk.JsonSchemaProjectionFormat(base_iri=_BASE, root=bundle.get_concept(name="note"))
    )
    await _check_receiver(result=note, bundle=bundle)
    schema = dk.JsonSchemaProjectionFormat(
        base_iri=_BASE,
        root=bundle.get_concept(name="order"),
        disclosure=dk.ProjectionDisclosure(publisher=True),
    )
    with pytest.raises(dk.AuthorizationError):
        _ = await model.export(
            bundle=bundle,
            store="artifacts",
            path="denied.json",
            format=replace(schema, base_iri=dk.Iri(value="https://other.example/")),
        )
    assert not (tmp_path / ".domain-kernel/artifacts").exists()
    stored = await model.export(
        bundle=bundle, store="artifacts", path="allowed.json", format=schema
    )
    assert stored.schema is not None
    direct = bundle.project(format=schema, authority=authority)
    assert stored.schema.assessment_hash == direct.assessment.content_hash
    assert (
        tmp_path / ".domain-kernel/artifacts" / stored.key
    ).read_bytes() == direct.schema.payload
    assert (await model.get_version(version=bundle.version)).serialize() == canonical


async def test_linkml_assessment_bounds_the_final_utf8_annotation(tmp_path: Path) -> None:
    pytest.importorskip("linkml_runtime")
    selection = dk.LinkmlProjectionFormat(
        base_iri=_BASE,
        syntax=dk.LinkmlSyntax.JSON,
        disclosure=dk.ProjectionDisclosure(approval_reason=True),
    )
    authority = _Permission()
    limit = 4 * 1024 * 1024

    def annotation_size(schema: dk.SchemaDocument) -> int:
        raw = read_portable_object(
            payload=schema.payload,
            expected_hash=schema.content_hash,
            resource="schema",
            max_bytes=2 * limit,
        )
        annotations = raw["annotations"]
        assert isinstance(annotations, dict)
        annotation = annotations["dk:projection"]
        assert isinstance(annotation, str)
        return len(annotation.encode())

    _, small = await _publish(tmp_path / "small", reason="a")
    overhead = annotation_size(small.project(format=selection, authority=authority).schema) - 1
    reason = "é" + "a" * (limit - overhead - len("é".encode()))
    model, exact = await _publish(tmp_path / "exact", reason=reason)
    schema = exact.project(format=selection, authority=authority).schema
    assert annotation_size(schema) == limit
    imported = dk.load_linkml(document=schema, model_info=model.info, reason="Review the schema.")
    assert imported.plan is not None, imported.issues

    _, over = await _publish(tmp_path / "over", reason=reason + "a")
    report = over.assess_projection(format=selection, authority=authority)
    assert not report.exportable
    assert report.issues[0].code == "linkml_annotation_size"
    with pytest.raises(dk.ProjectionBlockedError) as refused:
        _ = over.project(format=selection, authority=authority)
    assert refused.value.assessment == report


async def _qualify(model: dk.Model, limit: dk.Qualification, version: str) -> dk.DomainModelBundle:
    draft = await model.draft_changes()
    draft.revise_support(
        definition=await model.get_concept(name="order"),
        support=dk.ProposedSupport(origin=AUTHOR, qualifications=(limit,)),
        evidence=(),
    )
    case = await model.submit_changes(draft=draft, reason="Limit applicability.")
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Verified scope."))
    return await model.publish(
        publication=await model.prepare_publication(), version=version, reason=_REASON
    )


async def test_scope_change_blocks_each_profile_before_delivery_then_recovers(
    tmp_path: Path,
) -> None:
    pytest.importorskip("rdflib")
    pytest.importorskip("linkml_runtime")
    model, original = await _publish(tmp_path)
    before = original.serialize()
    limited = await _qualify(
        model,
        dk.Qualification(kind=dk.QualificationKind.CONDITION, clause="Domestic only."),
        "limited",
    )
    for selection in _formats(limited, dk.ProjectionDisclosure()):
        report = limited.assess_projection(format=selection)
        assert not report.exportable
        assert any(row.feature is dk.ProjectionFeature.REVIEW_SCOPE for row in report.findings)
        with pytest.raises(dk.ProjectionBlockedError) as refusal:
            _ = limited.project(format=selection)
        assert refusal.value.assessment == report
        if isinstance(selection, dk.LinkmlProjectionFormat):
            continue
        if isinstance(selection, dk.RdfProjectionFormat):
            with pytest.raises(dk.ProjectionBlockedError) as failure:
                _ = await model.export(
                    bundle=limited,
                    store="artifacts",
                    path="bad.ttl",
                    format=selection,
                    role=dk.RdfGraphRole.ONTOLOGY,
                )
        else:
            with pytest.raises(dk.ProjectionBlockedError) as failure:
                _ = await model.export(
                    bundle=limited, store="artifacts", path="bad.json", format=selection
                )
        assert failure.value.assessment == report
    assert not (tmp_path / ".domain-kernel/artifacts").exists()
    start = datetime(2026, 1, 1, tzinfo=UTC)
    bounded = await _qualify(
        model, dk.Qualification(kind=dk.QualificationKind.INTERVAL, valid_from=start), "bounded"
    )
    order = bounded.get_concept(name="order")
    rdf = bounded.project(format=dk.RdfProjectionFormat(base_iri=_BASE))
    with pytest.raises(ValueError, match="exactly one definition"):
        _ = rdf.get_term_iri(definition=original.get_concept(name="order"))
    assert rdf.get_term_iri(definition=order)
    schema = dk.JsonSchemaProjectionFormat(base_iri=_BASE, root=order)
    direct = bounded.project(format=schema)
    for result in (direct, rdf):
        (interval,) = (
            item
            for item in result.consumer_obligations
            if isinstance(item, dk.EffectiveIntervalObligation)
        )
        assert interval.owner.definition_revision == order.revision
        assert interval.valid_from == start
        assert start.isoformat().encode() in _distribution(result)
    with pytest.raises(dk.ProjectionBlockedError):
        _ = bounded.project(format=dk.LinkmlProjectionFormat(base_iri=_BASE))
    artifact = await model.export(
        bundle=bounded, store="artifacts", path="orders.json", format=schema
    )
    assert artifact.content_hash == direct.schema.content_hash
    assert (await model.get_version(version=original.version)).serialize() == before
