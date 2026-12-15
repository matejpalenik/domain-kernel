"""Mutate only a disposable SDK copy and check the same verifier used on the checkout."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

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


def test_forbidden_cold_import(tmp_path: Path) -> None:
    check = REPOSITORY_ROOT / "development/public_api/isolation.py"
    source = check.read_text()
    # pytest-cov opens SQLite in every subprocess before the probe runs.
    environment = os.environ.copy()
    _ = environment.pop("COVERAGE_PROCESS_START", None)
    _ = environment.pop("COVERAGE_PROCESS_CONFIG", None)
    probe = tmp_path / "cold.py"
    for extra in ("", "import sqlite3\n", ""):
        _ = probe.write_text(extra + source)
        result = subprocess.run(  # noqa: S603 - Execute only the reviewed import probe.
            [sys.executable, "-I", str(probe), ""],
            env=environment,
            capture_output=True,
            check=False,
            text=True,
        )
        if extra:
            assert result.returncode != 0
            assert "Unexpected runtime imports for root ['sqlite3']" in result.stderr
        else:
            assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("before", "replacement", "reason"),
    [
        ('"Client",', '"Client", "Client",', "Duplicate export classification"),
        ('owner = 80, consumer = "authoring.submit",', "owner = 80,", "consumer"),
        ('owner = 80, consumer = "authoring.submit",', 'consumer = "authoring.submit",', "owner"),
        (
            'primary = "Model.propose_change_plan"',
            'primary = "Model.submit_changes"',
            "no implemented contract",
        ),
        ('consumer = "core.author"', 'consumer = "core.missing"', "missing installed consumer"),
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
