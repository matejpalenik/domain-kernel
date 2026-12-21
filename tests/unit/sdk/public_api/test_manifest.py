from __future__ import annotations

import ast
import hashlib
import inspect
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from development.public_api.manifest import Contract
from development.public_api.verification import verify
from tests.support.repository_root import REPOSITORY_ROOT

if TYPE_CHECKING:
    from pathlib import Path


def test_retired_greeting_and_only_approved_inventory_change() -> None:
    assert not hasattr(dk, "hello")
    contract = Contract.load(root=REPOSITORY_ROOT)
    assert set(contract.removed) == {
        "hello",
        "Accept",
        "Reject",
        "Publication",
        "SemanticDocument",
        "SemanticGraphRole",
        "SemanticProjection",
        "ProjectionRequest",
        "RdfProjectionRequest",
        "LinkmlProjectionRequest",
        "JsonSchemaProjectionRequest",
    }
    storage = {"SQLite", "DatabaseInspection", "DatabaseCompatibilityError"}
    support = {
        "AttributionException",
        "AttributionPart",
        "AttributionSelector",
        "AuthoredOrigin",
        "ConfirmedOrigin",
        "DefinitionSupport",
        "EvidenceWitness",
        "ProposedSupport",
        "Qualification",
        "QualificationKind",
        "SourcedOrigin",
        "SupportDecision",
        "WitnessGroup",
        "WitnessRole",
    }
    evidence = {
        "EvidenceCapture",
        "EvidenceCaptureId",
        "EvidenceCursor",
        "EvidenceEntry",
        "EvidenceManifest",
        "EvidencePage",
        "EvidencePageStatus",
        "EvidenceReader",
        "EvidenceReadError",
        "EvidenceReadLimits",
        "EvidenceReadReason",
        "IssuedWitnessId",
        "SourceRole",
        "StrategyInvocationId",
    }
    strategy = {
        "AnswerStatus",
        "CellClaim",
        "ContextDefinition",
        "DefinitionProposal",
        "DiscoveryAnswer",
        "DiscoveryContext",
        "DiscoveryGap",
        "DiscoveryInput",
        "DiscoveryPipeline",
        "PipelineDescriptor",
        "ProposalAssertion",
        "ProposalBatch",
        "ProposalCitation",
        "ProposalGroup",
        "ProposalLimits",
        "ProposalMember",
        "ProposalOutcome",
        "ProposalValidationError",
        "ProposalValidator",
        "RecordClaim",
        "ReinvocationSafety",
        "ReportedUsage",
        "TextClaim",
        "ValidatedBatch",
    }
    review = {
        "AcceptChanges",
        "RejectChanges",
        "ImpactAssessment",
        "DiscoveryOutcome",
        "DiscoveryScope",
        "ScopeDisposition",
        "ModelDraft",
        "ReviewClosure",
        "ReviewGap",
        "ScopedReview",
    }
    publication = {
        "PreparedPublication",
        "AuthorizationPolicy",
        "AuthorizationError",
        "PublicationAuthority",
        "PublicationAuthorization",
    }
    exchange = {
        "EffectiveIntervalObligation",
        "JsonSchemaDocument",
        "JsonSchemaMapping",
        "JsonSchemaProjection",
        "JsonSchemaProjectionFormat",
        "LinkmlMapping",
        "LinkmlProjectionFormat",
        "Projection",
        "ProjectionAuthority",
        "ProjectionDisclosure",
        "ProjectionFormat",
        "RdfDocument",
        "RdfGraphRole",
        "RdfMapping",
        "RdfProjection",
        "RdfProjectionFormat",
    }
    added = storage | support | evidence | strategy | review | publication | exchange
    assert added <= set(dk.__all__)
    original = "\n".join(sorted((set(dk.__all__) - added) | contract.removed.keys()))
    # Independent fingerprint of the 465 names at eed629ef, including the retired greeting.
    expected = "fdc7632a7558c6f2be821466fd7b55e0de147cd49a3e0761093e4fefaac94398"
    assert hashlib.sha256(original.encode()).hexdigest() == expected
    for name in dk.__all__:
        assert getattr(dk, name) is not None, name


def test_composition_is_private() -> None:
    assert "transactions" not in inspect.signature(dk.ClientIntegrations).parameters
    assert "completion" not in inspect.signature(dk.LiteLLMGateway).parameters
    assert "Transaction" not in str(inspect.signature(dk.ClientIntegrations))


def test_review_stream_is_a_direct_generator() -> None:
    assert inspect.isasyncgenfunction(dk.Model.iter_review_cases)


def test_constructor_choices() -> None:
    assert "evidence" not in inspect.signature(dk.Activity).parameters
    assert "evidence" not in inspect.signature(dk.DomainModelBuilder.add_definition).parameters
    assert dk.PDF.model_fields["format"].init is False
    assert dk.ClientConfiguration.model_fields["schema_version"].init is False
    assert "format" in inspect.signature(dk.Ontology).parameters
    for descriptor in (dk.PDF, dk.CSV, dk.Excel, dk.Word):
        value = descriptor(path="text")
        assert value.model_dump()["format"] == value.format
        assert descriptor.model_validate(value.model_dump()) == value
        with pytest.raises(ValueError, match="format"):
            _ = descriptor.model_validate({**value.model_dump(), "format": "unknown"})


def test_contract_exists() -> None:
    manifest: Path = REPOSITORY_ROOT / "development/public_api/manifest.toml"
    assert manifest.is_file()
    verify(root=REPOSITORY_ROOT)


def test_host_reasoning_is_experimental_and_builtin_reasoning_is_planned() -> None:
    contract = Contract.load(root=REPOSITORY_ROOT)
    assert contract.names["OntologyReasoner"] == "experimental"
    assert contract.names["reason_ontology"] == "experimental"
    assert "OntologyReasoner.reason" in contract.operations
    assert "reason_ontology" in contract.operations
    assert contract.planned["reasoning"].consumer == "ontology.reasoning"
    assert "OwlReasoner" not in contract.names
    assert not hasattr(dk, "OwlReasoner")
    assert "Client.open_ontology" not in contract.operations
    assert "Model.recalculate_reference_pack_change" not in contract.operations


def test_public_consumers_use_one_import_root() -> None:
    consumers = REPOSITORY_ROOT / "development/public_api/consumers"
    for script in [
        REPOSITORY_ROOT / "examples/recruitment_quickstart.py",
        REPOSITORY_ROOT / "examples/embedding_acceptance.py",
        *consumers.glob("*.py"),
    ]:
        for node in ast.walk(ast.parse(script.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("domain_kernel.")
            if isinstance(node, ast.Import):
                assert not any(alias.name.startswith("domain_kernel.") for alias in node.names)


@pytest.mark.parametrize("version", [True, 1.0, 2, "1"])
def test_configuration_version_is_exact(version: object) -> None:
    with pytest.raises(ValueError, match="schema_version"):
        _ = dk.ClientConfiguration.model_validate({"schema_version": version})


def test_file_selectors_must_choose_exactly_one_location() -> None:
    with pytest.raises(ValueError, match="exactly one file"):
        _ = dk.PDF.model_validate({})
    location = dk.ReaderLocation(reader="inputs", path="report.pdf")
    with pytest.raises(ValueError, match="exactly one file"):
        _ = dk.PDF.model_validate({"path": "report.pdf", "location": location})
    assert (
        dk.PDF(location=location).resolved_location()
        == dk.PDF(path="report.pdf").resolved_location()
    )


def test_version_tags_survive_toml_and_reject_boolean_replacements(tmp_path: Path) -> None:
    path = tmp_path / "domain-kernel.toml"
    _ = path.write_text("schema_version = 1")
    assert dk.ClientConfiguration.from_toml(path=path).model_dump()["schema_version"] == 1
    _ = path.write_text("schema_version = true")
    with pytest.raises(dk.ConfigurationError):
        _ = dk.ClientConfiguration.from_toml(path=path)
