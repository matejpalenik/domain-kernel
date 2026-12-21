"""Mutate only a disposable SDK copy and check the same verifier used on the checkout."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

from development.public_api.manifest import Contract, Journey
from development.public_api.verification import verify
from tests.support.repository_root import REPOSITORY_ROOT

if TYPE_CHECKING:
    from pathlib import Path


_OTHER_IDENTIFIER = "domain_kernel.modeling.domain.identifiers.definition_id"


@pytest.fixture(scope="module")
def copy_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("disposable")
    for folder in ("src/domain_kernel", "development/public_api"):
        _ = shutil.copytree(
            REPOSITORY_ROOT / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__")
        )
    verify(root=root)
    return root


@pytest.mark.parametrize(
    ("filename", "before", "after", "diagnostic"),
    [
        (
            "__init__.py",
            "from typing import TYPE_CHECKING",
            "from typing import TYPE_CHECKING\nfrom pathlib import Path as Sneaky",
            "unclassified export Sneaky",
        ),
        (
            "projects/domain/project_info.py",
            "frozen=True",
            "frozen=False",
            "ProjectInfo.construction",
        ),
        (
            "shared/domain/value_objects/quantity_required_check.py",
            "kw_only=True",
            "kw_only=True, init=False",
            "QuantityRequiredCheck.construction",
        ),
        (
            "shared/domain/value_objects/quantity_required_check.py",
            "structure: DefinitionReference",
            "structure: DefinitionReference = field(kw_only=False)",
            "QuantityRequiredCheck.construction",
        ),
        (
            "shared/identifiers/opaque_identifier.py",
            "kw_only=False",
            "kw_only=True",
            "ActivityId.construction",
        ),
        (
            "shared/identifiers/opaque_identifier.py",
            "value: str",
            "value: str = field(kw_only=True)",
            "ActivityId.construction",
        ),
        (
            "shared/domain/value_objects/page.py",
            "class Page[T]",
            "class Page[T: str]",
            "Page.type_parameters",
        ),
        (
            "shared/domain/value_objects/page.py",
            "class Page[T]",
            "class Page[T = str]",
            "Page.type_parameters",
        ),
        (
            "shared/domain/value_objects/page.py",
            "class Page[T]",
            "class Page[T: CatalogTransaction]",
            "Page exposes internal type CatalogTransaction",
        ),
        (
            "shared/domain/value_objects/page.py",
            "class Page[T]",
            "class Page[T = CatalogTransaction]",
            "Page exposes internal type CatalogTransaction",
        ),
        (
            "discovery/application/errors/inference_error.py",
            "self.issue:",
            "self.problem:",
            "InferenceError.issue",
        ),
        (
            "review/domain/errors/invalid_decision_error.py",
            "self.issues:",
            "self.problems:",
            "InvalidDecisionError.issues",
        ),
        (
            "modeling/domain/errors/projection_blocked_error.py",
            "self.assessment:",
            "self.report:",
            "ProjectionBlockedError.assessment",
        ),
        (
            "discovery/application/errors/inference_error.py",
            "self.issue: Issue | None",
            "self.issue: tuple[CatalogTransaction, ...]",
            "InferenceError.issue exposes internal type CatalogTransaction",
        ),
        (
            "client.py",
            "class Client:",
            "class Client:\n    new_constant = 42",
            "Client.new_constant",
        ),
        (
            "projects/domain/project_info.py",
            "from domain_kernel.projects.domain.identifiers.project_id import ProjectId",
            f"from {_OTHER_IDENTIFIER} import DefinitionId as ProjectId",
            "ProjectInfo.id",
        ),
        (
            "projects/domain/project_info.py",
            "from domain_kernel.projects.domain.identifiers.project_id import ProjectId",
            "from builtins import str as ProjectId",
            "ProjectInfo.id",
        ),
        (
            "projects/domain/project_info.py",
            "id: ProjectId",
            'id: "UnknownProjectId"',
            "ProjectInfo.id",
        ),
        (
            "discovery/infrastructure/litellm_gateway.py",
            'DEFAULT_MODEL = "openai/gpt-6-luna"',
            'DEFAULT_MODEL = "other"',
            "LiteLLMGateway.model",
        ),
        (
            "sources/application/contracts.py",
            "header_row: PositiveInt = 1",
            'header_row: PositiveInt = Field(default=1, alias="header")',
            "CSV.header_row",
        ),
        (
            "sources/application/contracts.py",
            "header_row: PositiveInt = 1",
            'header_row: PositiveInt = Field(default=1, validation_alias="header")',
            "CSV.header_row",
        ),
        (
            "configuration.py",
            "Field(default_factory=SQLite)",
            'Field(default_factory=SQLite, alias="db")',
            "ClientConfiguration.database",
        ),
        (
            "configuration.py",
            'extra="forbid",',
            'extra="forbid", alias_generator=str.upper,',
            "AuthorizationPolicy.alias_generator",
        ),
        (
            "shared/domain/value_objects/cardinality_bounds.py",
            "Count(value=1)",
            "Count(value=2)",
            "CardinalityBounds.maximum",
        ),
        (
            "modeling/domain/interchange.py",
            '"dk-rdf/1.0"',
            '"dk-rdf/2.0"',
            "RdfMapping.DK_RDF_V1",
        ),
        (
            "shared/domain/value_objects/terminology.py",
            "EMPTY_TERMINOLOGY = Terminology()",
            (
                "from domain_kernel.shared.domain.value_objects.label_text import LabelText\n"
                "from domain_kernel.shared.domain.value_objects.language_tag import LanguageTag\n"
                'preferred_label = LocalizedLabel(text=LabelText(value="Name"), '
                'language=LanguageTag(value="en"))\n'
                "EMPTY_TERMINOLOGY = Terminology(labels=(preferred_label,))"
            ),
            "Concept.terminology",
        ),
        (
            "sources/application/ports.py",
            "@runtime_checkable\nclass SourceReader",
            "class SourceReader",
            "SourceReader.protocol",
        ),
        (
            "sources/application/ports.py",
            "class SeekableBytes(Protocol, metaclass=ABCMeta)",
            "class SeekableBytes(metaclass=ABCMeta)",
            "SeekableBytes.protocol",
        ),
        (
            "modeling/domain/errors/definition_not_found_error.py",
            '"definition_not_found"',
            '"missing_definition"',
            "DefinitionNotFoundError.diagnostic_code",
        ),
        (
            "shared/errors/unsupported_capability_error.py",
            '"unsupported_capability"',
            '"unsupported_operation"',
            "ProjectionBlockedError.diagnostic_code",
        ),
        (
            "configuration_error.py",
            'code="configuration_error"',
            'code="invalid_configuration"',
            "ConfigurationError.diagnostic_code",
        ),
        (
            "shared/domain/entities/definition.py",
            "bound=DefinitionBody",
            "bound=object",
            "BodyT_co.typevar",
        ),
        ("__init__.py", '    "Client",', "", "missing export Client"),
        (
            "__init__.py",
            '    "Client",',
            '    "Client", "Unclassified",',
            "unclassified export Unclassified",
        ),
        ("client.py", "limit: int = 50", "count: int = 50", "Client.list_projects"),
        ("client.py", "limit: int = 50", "limit: int = 51", "Client.list_projects"),
        (
            "modeling/application/ontology.py",
            "request: ReasoningRequest, limits: OntologyLimits",
            "request: ReasoningRequest, limits: OntologyLimits, java_home: str | None = None",
            "OntologyReasoner.reason",
        ),
        (
            "client.py",
            "class Client:",
            "class Client:\n    def surprise(self) -> None: ...",
            "Client.surprise",
        ),
        ("client.py", "-> Page[ProjectInfo]", "-> CatalogTransaction", "CatalogTransaction"),
        (
            "projects/domain/project_info.py",
            "id: ProjectId",
            "id: tuple[CatalogTransaction, ...]",
            "ProjectInfo.id",
        ),
        ("projects/domain/project_info.py", "id: ProjectId", "id: str", "ProjectInfo.id"),
        (
            "review/domain/enums/case_status.py",
            'PENDING = "pending"',
            'PENDING = "waiting"',
            "CaseStatus.PENDING",
        ),
        ("modeling/api/model.py", "yield case", "return case", "Model.iter_review_cases"),
        (
            "modeling/api/model.py",
            "revision: int | None = None,\n    ) -> Definition:",
            "revision: int | None = 1,\n    ) -> Definition:",
            "implementation.Model.get_definition",
        ),
        (
            "modeling/api/model.py",
            "revision: int | None = None,\n    ) -> Definition:",
            (
                "revision: int | None = None,\n"
                "        transaction: CatalogTransaction | None = None,\n    ) -> Definition:"
            ),
            "Model.get_definition.transaction exposes internal type CatalogTransaction",
        ),
        (
            "modeling/api/model.py",
            "name: str, definition_id: None = None",
            "name: str, definition_id: DefinitionId | None = None",
            "Model.get_definition",
        ),
    ],
)
def test_contract_and_restoration(
    copy_root: Path,
    filename: str,
    before: str,
    after: str,
    diagnostic: str,
) -> None:
    target = copy_root / "src/domain_kernel" / filename
    original = target.read_text()
    assert before in original
    changed = original.replace(before, after, 1)
    if "field(" in after and "import dataclass, field" not in original:
        changed = changed.replace("import dataclass", "import dataclass, field", 1)
    if "CatalogTransaction" in after:
        changed += (
            "\nfrom domain_kernel.shared.application.protocols.catalog_transaction "
            "import CatalogTransaction\n"
        )
    if diagnostic == "missing export Client":
        changed = changed.replace("    from domain_kernel.client import Client\n", "").replace(
            'if name == "Client":', 'if name == "removed":'
        )
    try:
        _ = target.write_text(changed)
        with pytest.raises(ValueError, match=re.escape(diagnostic)) as error:
            verify(root=copy_root)
        assert diagnostic in str(error.value)
    finally:
        _ = target.write_text(original)
    verify(root=copy_root)


def test_private_relocation(copy_root: Path) -> None:
    package = copy_root / "src/domain_kernel"
    original = package / "projects/domain/project_info.py"
    moved = original.with_name("relocated.py")
    _ = original.rename(moved)
    try:
        _ = original.write_text("from domain_kernel.projects.domain.relocated import ProjectInfo\n")
        verify(root=copy_root)
    finally:
        _ = moved.replace(original)
    verify(root=copy_root)


@pytest.mark.parametrize(
    ("stage", "injection", "diagnostic"),
    [
        ("", "import sqlite3", "Unexpected runtime imports for root ['sqlite3']"),
        (
            "OntologyReasoner",
            'sys.audit("subprocess.Popen", "java", ["java", "-version"], None, None)',
            "Unexpected process launch during cold import: subprocess.Popen",
        ),
    ],
)
def test_forbidden_cold_import(tmp_path: Path, stage: str, injection: str, diagnostic: str) -> None:
    check = REPOSITORY_ROOT / "development/public_api/isolation.py"
    source = check.read_text()
    # pytest-cov opens SQLite in every subprocess before the probe runs.
    environment = os.environ.copy()
    _ = environment.pop("COVERAGE_PROCESS_START", None)
    _ = environment.pop("COVERAGE_PROCESS_CONFIG", None)
    probe = tmp_path / "cold.py"
    start = '    package = import_module("domain_kernel")'
    assert start in source
    for extra in ("", injection, ""):
        _ = probe.write_text(source.replace(start, f"    {extra}\n{start}"))
        result = subprocess.run(  # noqa: S603 - Execute only the reviewed import probe.
            [sys.executable, "-I", str(probe), stage],
            env=environment,
            capture_output=True,
            check=False,
            text=True,
        )
        if extra:
            assert result.returncode != 0
            assert diagnostic in result.stderr
        else:
            assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("before", "replacement", "reason"),
    [
        ('"Client",', '"Client", "Client",', "Duplicate export classification"),
        ('owner = 78, consumer = "setup.restore",', "owner = 78,", "consumer"),
        ('owner = 78, consumer = "setup.restore",', 'consumer = "setup.restore",', "owner"),
        (
            'owner = 123, consumer = "ontology.reasoning",',
            'consumer = "ontology.reasoning",',
            r"planned\.reasoning\.owner",
        ),
        (
            'owner = 123, consumer = "ontology.reasoning",',
            "owner = 123,",
            r"planned\.reasoning\.consumer",
        ),
        (
            "ontology_inspection = {",
            "# ontology_inspection = {",
            "missing planned journey ontology_inspection",
        ),
        (
            "pack_authoring = { owner = 124,",
            "pack_authoring = { owner = 126,",
            "pack_authoring expected owner 124",
        ),
        (
            'consumer = "ontology.conversion"',
            'consumer = "exchange.owl"',
            "ontology_conversion expected consumer ontology.conversion",
        ),
        (
            'consumer = "exchange.owl"',
            'consumer = "ontology.reasoning"',
            "owl expected consumer exchange.owl",
        ),
        (
            'primary = "Model.propose_change_plan"',
            'primary = "Model.discover_deferred"',
            "no implemented contract",
        ),
        (
            'primary = "DomainModelBundle.deserialize"',
            'primary = "ReferencePack.deserialize"',
            r"missing installed consumer consumption\.read for ReferencePack\.deserialize",
        ),
        (
            'primary = "Model.get_definition"',
            'primary = "DomainModelBundle.get_concept"',
            r"missing installed consumer core\.review for DomainModelBundle\.get_concept",
        ),
        ('consumer = "core.author"', 'consumer = "core.missing"', "missing installed consumer"),
        (
            'consumer = "authoring.support"',
            'consumer = "authoring.missing"',
            r"support expected consumer authoring\.support, found authoring\.missing",
        ),
        ('core = "core"', 'core = "unknown"', "Unknown installation profile unknown"),
        ('core = "core"', 'core = "ontology"', r"unregistered installed consumer core\.projects"),
        (
            "[runners]",
            '[runners]\nunused = "core"',
            "Unused installed consumer script unused",
        ),
        (
            'consumer = "exchange.project"',
            'consumer = "ontology.reasoning"',
            r"ontology\.reasoning.*projection.*reasoning",
        ),
        (
            'consumer = "review.pending"',
            'consumer = "packs.upgrade"',
            r"packs\.upgrade.*inspection.*pack_upgrade",
        ),
        (
            'consumer = "core.author"',
            'consumer = "packs.upgrade"',
            r"packs\.upgrade.*authoring.*pack_upgrade",
        ),
        (
            'consumer = "authoring.submit"',
            'consumer = "review.decide"',
            r"review\.decide.*corrections.*draft",
        ),
    ],
)
def test_manifest_cannot_promote_unverified_routes(
    copy_root: Path, before: str, replacement: str, reason: str
) -> None:
    manifest = copy_root / "development/public_api/manifest.toml"
    original = manifest.read_text()
    assert before in original
    try:
        _ = manifest.write_text(original.replace(before, replacement, 1))
        with pytest.raises(ValueError, match=reason):
            verify(root=copy_root)
    finally:
        _ = manifest.write_text(original)
    verify(root=copy_root)


@pytest.mark.parametrize(
    ("consumer", "reason"),
    [
        ("core.projects", "pack_upgrade expected consumer packs.upgrade"),
        ("packs.upgrade", "missing installed consumer packs.upgrade for Client.__init__"),
    ],
)
def test_pack_upgrade_cannot_borrow_coverage(copy_root: Path, consumer: str, reason: str) -> None:
    manifest = copy_root / "development/public_api/manifest.toml"
    original = manifest.read_text()
    planned = next(line for line in original.splitlines() if line.startswith("pack_upgrade ="))
    promoted = f"""
[journeys.pack_upgrade]
primary = "Client.__init__"
consumer = "{consumer}"
lifecycle = "Unrelated operation"
errors = []
"""
    try:
        _ = manifest.write_text(original.replace(planned, "") + promoted)
        with pytest.raises(ValueError, match=re.escape(reason)):
            verify(root=copy_root)
    finally:
        _ = manifest.write_text(original)
    verify(root=copy_root)


@pytest.mark.parametrize("task", sorted(Contract.load(root=REPOSITORY_ROOT).planned))
def test_promotion_preserves_each_reserved_consumer(task: str) -> None:
    contract = Contract.load(root=REPOSITORY_ROOT)
    planned = dict(contract.planned)
    expected = planned.pop(task)
    borrowed = Journey(
        primary="Model.get_concept",
        consumer="core.review",
        lifecycle="Reuse a lookup that already runs in the review scenario.",
        errors=[],
    )

    with pytest.raises(
        ValueError, match=re.escape(f"{task} expected consumer {expected.consumer}")
    ):
        _ = Contract.model_validate(
            {
                **contract.model_dump(),
                "planned": planned,
                "journeys": {**contract.journeys, task: borrowed},
            }
        )


def test_standalone_consumer_cannot_escape_the_matrix(copy_root: Path) -> None:
    script = copy_root / "development/public_api/consumers/extra.py"
    try:
        _ = script.write_text("raise RuntimeError('should run')\n")
        with pytest.raises(ValueError, match="Unregistered consumer script extra"):
            verify(root=copy_root)
    finally:
        script.unlink(missing_ok=True)
    verify(root=copy_root)


def test_unregistered_consumer_cannot_qualify_a_planned_route(copy_root: Path) -> None:
    directory = copy_root / "development/public_api"
    manifest = directory / "manifest.toml"
    script = directory / "consumers/ontology.py"
    original = manifest.read_text()
    planned = next(line for line in original.splitlines() if line.startswith("reasoning ="))
    promoted = """
[journeys.reasoning]
primary = "Client.__init__"
consumer = "ontology.reasoning"
lifecycle = "Unrelated operation"
errors = []
"""
    try:
        _ = manifest.write_text(original.replace(planned, "") + promoted)
        _ = script.write_text(
            """import domain_kernel as dk

def reasoning() -> None:
    _ = dk.Client()
    raise RuntimeError('consumer failed')

if __name__ == '__main__':
    reasoning()
"""
        )
        with pytest.raises(
            ValueError, match=r"unregistered installed consumer ontology\.reasoning"
        ):
            verify(root=copy_root)
    finally:
        _ = manifest.write_text(original)
        script.unlink(missing_ok=True)
    verify(root=copy_root)


def test_unexecuted_consumer_does_not_establish_coverage(copy_root: Path) -> None:
    script = copy_root / "development/public_api/consumers/core.py"
    source = script.read_text()
    try:
        _ = script.write_text(
            source.replace("await discovery(model=model, revision=revision)", "pass")
        )
        with pytest.raises(ValueError, match=r"missing installed consumer core\.discovery"):
            verify(root=copy_root)
    finally:
        _ = script.write_text(source)
    verify(root=copy_root)
