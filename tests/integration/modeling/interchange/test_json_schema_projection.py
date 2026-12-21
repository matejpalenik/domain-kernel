"""Check portable business records with an independent JSON Schema validator."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain_kernel import (
    AcceptChanges,
    AttributeDefinition,
    Client,
    ClientConfiguration,
    CollectionKind,
    Count,
    DecimalFacets,
    DecimalPrecision,
    DecimalScale,
    DefinitionId,
    DefinitionKindMismatchError,
    DefinitionNotFoundError,
    DomainModelBuilder,
    Iri,
    JsonSchemaProjectionFormat,
    KeyDefinition,
    LinkmlProjectionFormat,
    MappingId,
    ModelKind,
    Nullability,
    PinnedDefinitionReference,
    ProjectionBlockedError,
    ProjectionFeature,
    RdfGraphRole,
    ReferenceTargetObligation,
    RelationshipCardinality,
    ScopeMismatchError,
    StaleStateError,
)
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from pathlib import Path

    from domain_kernel import DomainModelBundle, Model

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
_BASE = Iri(value="https://example.org/recruitment/")


async def _release(*, path: Path) -> tuple[Model, DomainModelBundle, DefinitionId]:
    project = await Client(
        actor="editor", config=ClientConfiguration(base_dir=path)
    ).create_project(name="recruitment")
    model = await project.create_model(
        name="observed", kind=ModelKind.OBSERVED, description="Recruitment review."
    )
    builder = DomainModelBuilder(authorship=AUTHOR, model_info=model.info)
    identifier = AttributeDefinition.string(name="identifier", required=True)
    fields = [
        AttributeDefinition.string(
            name=f"{presence}-{minimum}",
            required=presence == "required",
            collection=CollectionKind.SET,
            min_items=Count(value=minimum),
            max_items=Count(value=1),
        )
        for presence in ("required", "optional")
        for minimum in (0, 1)
    ]
    candidate = builder.add_concept(
        name="applicant",
        meaning="An applicant for recruitment.",
        attributes=[
            identifier,
            *fields,
            AttributeDefinition.string(name="note", nullability=Nullability.ALLOWED),
        ],
        keys=[KeyDefinition(name="lookup", attributes=[identifier.id])],
    )
    _ = builder.add_concept(
        name="salary",
        meaning="A bounded salary.",
        attributes=[
            AttributeDefinition.decimal(
                name="amount",
                facets=DecimalFacets(
                    precision=DecimalPrecision(value=4), scale=DecimalScale(value=2)
                ),
            )
        ],
    )
    relation = builder.add_relationship(
        name="refers",
        meaning="An applicant refers another applicant.",
        source=candidate,
        target=candidate,
        cardinality=RelationshipCardinality.many_to_many(),
    )
    plan = builder.build_change_plan(reason="Approve the published shape.")
    case = await model.propose_change_plan(plan=plan)
    _ = await model.record_decision(case=case, decision=AcceptChanges(reason=plan.reason))
    prepared = await model.prepare_publication()
    release = await model.publish(
        publication=prepared, version="1.0.0", reason="Deliver the contract."
    )
    return model, release, relation


async def test_schema_presence_bounds_and_normalized_delivery(tmp_path: Path) -> None:
    model, bundle, _ = await _release(path=tmp_path)
    applicant = bundle.get_concept(name="applicant")
    inputs = [
        JsonSchemaProjectionFormat(root=applicant, base_iri=_BASE),
        JsonSchemaProjectionFormat(root=applicant.id, base_iri=_BASE),
        JsonSchemaProjectionFormat(
            root=PinnedDefinitionReference(
                model=bundle.model_version,
                definition_id=applicant.id,
                definition_revision=applicant.revision,
            ),
            base_iri=_BASE,
        ),
    ]
    reports = [bundle.assess_projection(format=request) for request in inputs]
    assert all(report.exportable and report == reports[0] for report in reports)
    results = [
        await model.export(
            bundle=bundle,
            store="artifacts",
            path="applicant.schema.json",
            format=request,
            idempotency_key="schema-delivery",
        )
        for request in inputs
    ]
    assert all(artifact == results[0] for artifact in results)
    assert results[0].consumer_obligations == reports[0].consumer_obligations
    assert results[0].schema is not None
    assert results[0].schema.root == inputs[-1].root
    direct = bundle.project(format=inputs[0])
    assert results[0].schema.mapping_version == direct.mapping.id.value == "dk-json-schema/2.0"
    assert (
        results[0].schema.assessment_hash
        == direct.assessment.content_hash
        == reports[0].content_hash
    )
    assert results[0].content_hash == direct.schema.content_hash
    path = tmp_path / ".domain-kernel/artifacts" / results[0].key
    _ = await asyncio.to_thread(
        subprocess.run,
        [
            sys.executable,
            "-I",
            "-c",
            """
import json
import sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
schema = json.loads(Path(sys.argv[1]).read_bytes())
assert schema["x-domain-kernel"]["mapping"] == "dk-json-schema/2.0"
duties = schema["x-domain-kernel"]["consumer_obligations"]
assert {duty["check"] for duty in duties} >= {"key_enforcement", "relationship_enforcement"}
assert all(duty["scope"] and duty["parameters"] for duty in duties)
Draft202012Validator.check_schema(schema)
contract = Draft202012Validator(schema, format_checker=FormatChecker())
by_ref = schema['$defs'][schema['$ref'].removeprefix('#/$defs/')]
def example(**values):
    base = {'@id': 'https://example.org/applicants/1',
            '@type': by_ref['properties']['@type']['const'],
            'identifier': 'app-1', 'required-0': [], 'required-1': ['one']}
    return base | values
assert contract.is_valid(example())
assert contract.is_valid(example(note=None))
for field, minimum, required in (
    ('required-0', 0, True), ('required-1', 1, True),
    ('optional-0', 0, False), ('optional-1', 1, False),
):
    skipped = example()
    skipped.pop(field, None)
    assert contract.is_valid(skipped) is not required
    assert contract.is_valid(example(**{field: []})) is (minimum == 0)
    assert not contract.is_valid(example(**{field: None}))
    assert contract.is_valid(example(**{field: ['one']}))
    assert not contract.is_valid(example(**{field: ['one','two']}))
assert not contract.is_valid(example(**{'@id': 'relative'}))
assert 'minItems' not in by_ref['properties']['note']
relationship = next(name for name in by_ref['properties'] if name.startswith('rel:'))
peer = {'@id': 'https://example.org/applicants/2',
        '@type': by_ref['properties']['@type']['const']}
assert contract.is_valid(example(**{relationship: [peer]}))
key = next(item for item in duties if item["check"] == "key_enforcement")
columns = [field["name"] for field in key["parameters"]["attributes"]]
assert columns == ["identifier"]
def acceptable(records):
    assert all(contract.is_valid(item) for item in records)
    values = {tuple(row[name] for name in columns) for row in records}
    ids = {row["@id"] for row in records}
    return len(values) == len(records) and all(
        target["@id"] in ids for row in records for target in row.get(relationship, [])
    )
referrer = example(**{relationship: [peer]})
assert not acceptable([referrer])
assert not acceptable([referrer, example(**peer)])
assert acceptable([referrer, example(identifier="app-2", **peer)])
assert not contract.is_valid(example(identifier=123))
assert not contract.is_valid(example(**{relationship: [peer | {'display': 'Extra'}]}))
""",
            str(path),
        ],
        check=True,
        timeout=10,
        capture_output=True,
    )


async def test_invalid_roots_and_unsupported_projection_preserve_bundle(tmp_path: Path) -> None:
    model, bundle, relation = await _release(path=tmp_path)
    _, foreign, _ = await _release(path=tmp_path / "second")
    applicant = bundle.get_concept(name="applicant")
    with pytest.raises(ValueError, match="stale_support_digest"):
        _ = replace(applicant, display_name="Substituted label")
    for root, error in (
        (foreign.get_concept(name="applicant"), ScopeMismatchError),
        (DefinitionId(value="missing"), DefinitionNotFoundError),
        (relation, DefinitionKindMismatchError),
        (replace(applicant, display_name="Substituted label", support=None), StaleStateError),
    ):
        with pytest.raises(error):
            _ = bundle.assess_projection(
                format=JsonSchemaProjectionFormat(root=root, base_iri=_BASE)
            )
    request = JsonSchemaProjectionFormat(root=bundle.get_concept(name="salary"), base_iri=_BASE)
    report = bundle.assess_projection(format=request)
    assert not report.exportable
    assert any(finding.feature is ProjectionFeature.DECIMAL_FACETS for finding in report.findings)
    with pytest.raises(ProjectionBlockedError) as failure:
        _ = await model.export(
            bundle=bundle,
            store="artifacts",
            path="salary.schema.json",
            format=request,
        )
    assert failure.value.assessment == report
    with pytest.raises(TypeError, match="only for an RDF"):
        _ = await model.export(
            bundle=bundle,
            store="artifacts",
            path="wrong-role.json",
            format=request,  # pyright: ignore[reportArgumentType] -- exercise untyped misuse.
            role=RdfGraphRole.ONTOLOGY,
        )
    assert not (tmp_path / ".domain-kernel/artifacts").exists()
    assert type(bundle).deserialize(payload=bundle.serialize()) == bundle


async def test_exact_dependency_root_and_unavailable_mapping(tmp_path: Path) -> None:
    _, dependency, _ = await _release(path=tmp_path)
    project = await Client(
        actor="editor", config=ClientConfiguration(base_dir=tmp_path)
    ).get_project(name="recruitment")
    model = await project.create_model(
        name="local",
        kind=ModelKind.PROPOSED,
        description="Reuse the reviewed shape.",
        dependencies=[dependency.model_version],
    )
    concept = dependency.get_concept(name="applicant")
    pin = PinnedDefinitionReference(
        model=dependency.model_version,
        definition_id=concept.id,
        definition_revision=concept.revision,
    )
    builder = DomainModelBuilder(authorship=AUTHOR, model_info=model.info)
    _ = builder.add_concept(
        name="interview-record",
        meaning="An interview with one applicant.",
        attributes=[AttributeDefinition.reference(name="applicant", target=pin, required=True)],
    )
    plan = builder.build_change_plan(reason="Review the exact applicant reference.")
    case = await model.propose_change_plan(plan=plan)
    _ = await model.record_decision(case=case, decision=AcceptChanges(reason=plan.reason))
    prepared = await model.prepare_publication()
    bundle = await model.publish(
        publication=prepared, version="1.0.0", reason="Deliver the exact reuse."
    )
    report = bundle.assess_projection(format=JsonSchemaProjectionFormat(root=pin, base_iri=_BASE))
    assert report.exportable
    assert isinstance(report.request, JsonSchemaProjectionFormat)
    assert report.request.root == pin
    local = bundle.project(
        format=JsonSchemaProjectionFormat(
            root=bundle.get_concept(name="interview-record"), base_iri=_BASE
        )
    )
    assert dependency.content_hash.value.encode() in local.schema.payload
    assert any(
        isinstance(duty, ReferenceTargetObligation) and duty.target == pin
        for duty in local.consumer_obligations
    )
    assert all(
        item.location.definition.model == dependency.model_version for item in report.findings
    )
    with pytest.raises(StaleStateError):
        _ = bundle.assess_projection(
            format=JsonSchemaProjectionFormat(
                root=replace(pin, definition_revision=pin.definition_revision + 1),
                base_iri=_BASE,
            )
        )
    with pytest.raises(TypeError, match="LinkML mapping"):
        _ = replace(
            LinkmlProjectionFormat(base_iri=_BASE), mapping=MappingId(value="unsupported/1.0")
        )
    assert not (tmp_path / ".domain-kernel/artifacts").exists()
