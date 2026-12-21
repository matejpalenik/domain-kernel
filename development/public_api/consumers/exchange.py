"""Project a transferred release without access to the producer's workspace."""

import sys
from importlib.util import find_spec
from pathlib import Path
from typing import assert_type

import domain_kernel as dk


def inspect_result(*, bundle: dk.DomainModelBundle, selection: dk.ProjectionFormat) -> None:
    """Check that the shared result contract is usable before narrowing."""
    result = assert_type(bundle.project(format=selection), dk.Projection)
    report = bundle.assess_projection(format=selection)
    if (result.model, result.mapping, result.issues, result.consumer_obligations) != (
        report.model,
        report.mapping,
        report.issues,
        report.consumer_obligations,
    ):
        raise RuntimeError("Projection differs from assessment")


def project(*, bundle: dk.DomainModelBundle) -> None:
    """Use each concrete result through the single typed entry point."""
    base = dk.Iri(value="https://example.org/receiving/")
    receipt = bundle.get_concept(name="receipt")
    shape = dk.JsonSchemaProjectionFormat(base_iri=base, root=receipt)
    schema = assert_type(bundle.project(format=shape), dk.JsonSchemaProjection)
    if not schema.schema.payload:
        raise RuntimeError("Missing JSON Schema")
    if schema.mapping.id is not dk.JsonSchemaMapping.DK_JSON_SCHEMA_V2:
        raise RuntimeError("Unexpected JSON Schema profile")
    inspect_result(bundle=bundle, selection=shape)
    if find_spec("rdflib") is not None:
        graph = dk.RdfProjectionFormat(base_iri=base, mapping=dk.RdfMapping.DK_RDF_V1)
        rdf = assert_type(bundle.project(format=graph), dk.RdfProjection)
        _ = assert_type(rdf.get_term_iri(definition=receipt), dk.Iri)
        _ = assert_type(rdf.get_document(role=dk.RdfGraphRole.ONTOLOGY), dk.RdfDocument)
        if rdf.mapping.id.value != "dk-rdf/1.0":
            raise RuntimeError("Unexpected RDF profile")
        inspect_result(bundle=bundle, selection=graph)
    if find_spec("linkml_runtime") is not None:
        transfer = dk.LinkmlProjectionFormat(base_iri=base, syntax=dk.LinkmlSyntax.JSON)
        linkml = assert_type(bundle.project(format=transfer), dk.LinkmlProjection)
        if not linkml.schema.payload:
            raise RuntimeError("Missing LinkML schema")
        inspect_result(bundle=bundle, selection=transfer)


if __name__ == "__main__":
    project(
        bundle=dk.DomainModelBundle.deserialize(
            payload=Path("release.json").read_bytes(),
            expected_payload_hash=dk.ContentHash(value=sys.argv[1]),
        )
    )
