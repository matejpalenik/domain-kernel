from __future__ import annotations

import ast
import os
import subprocess
import sys
from importlib.util import resolve_name
from typing import TYPE_CHECKING

import pytest

from tests.support.repository_root import REPOSITORY_ROOT

if TYPE_CHECKING:
    from pathlib import Path


def _allowed_composition(*, path: Path, tree: ast.Module, node: ast.AST, target: str) -> bool:
    # Only the detached projection loader may resolve the interchange facade.
    if path.as_posix() != "modeling/domain/portable/bundle.py" or not isinstance(node, ast.Call):
        return False
    operation = {
        "domain_kernel.interchange": "_projection_module",
    }
    return any(
        isinstance(owner, ast.FunctionDef)
        and owner.name == operation.get(target)
        and node in ast.walk(owner)
        for owner in ast.walk(tree)
    )


def _targets(*, node: ast.AST, parent: str, loader_names: set[str]) -> tuple[str, ...]:
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        module = resolve_name("." * node.level + (node.module or ""), parent)
        return (module, *(f"{module}.{alias.name}" for alias in node.names))
    if isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] in loader_names:
        inputs = [*node.args[:1], *(arg.value for arg in node.keywords if arg.arg == "name")]
        return tuple(
            resolve_name(arg.value, parent)
            for arg in inputs
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
        )
    return ()


def _loader_names(tree: ast.Module) -> set[str]:
    loader_names = {"__import__", "import_module"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in {"importlib", "builtins"}:
            loader_names.update(
                alias.asname or alias.name for alias in node.names if alias.name in loader_names
            )
    return loader_names


def _imports(*, path: Path, package: Path) -> list[str]:
    parent = ".".join(("domain_kernel", *path.relative_to(package).parent.parts))
    tree = ast.parse(path.read_text(encoding="utf-8"))
    loader_names = _loader_names(tree)
    violations: list[str] = []
    layer = path.relative_to(package).parts[:-1]
    forbidden = {"infrastructure", "api"}
    if "domain" in layer:
        forbidden.add("application")
    for node in ast.walk(tree):
        if not isinstance(node, (ast.ImportFrom, ast.Import, ast.Call)):
            continue
        targets = _targets(node=node, parent=parent, loader_names=loader_names)
        if (
            "application" in layer
            and isinstance(node, ast.ImportFrom)
            and targets
            == (
                "domain_kernel.reference_packs.api.packs",
                "domain_kernel.reference_packs.api.packs.ReferencePack",
            )
        ):
            continue
        for target in targets:
            parts = target.split(".")
            if parts[0] != "domain_kernel":
                continue
            if (
                "domain" in layer
                and target
                in {
                    "domain_kernel.bundles",
                    "domain_kernel.interchange",
                }
                and not _allowed_composition(
                    path=path.relative_to(package), tree=tree, node=node, target=target
                )
            ):
                violations.append(f"Unapproved composition in {path.name} via {target}")
            if len(parts) == 1 or (
                {"application", "domain"}.intersection(layer) and forbidden.intersection(parts[1:])
            ):
                violations.append(f"{path.relative_to(package)}:{node.lineno} imports {target}")
                break
    return violations


def test_sdk_import_boundaries() -> None:
    package = REPOSITORY_ROOT / "src/domain_kernel"
    modules = sorted(package.rglob("*.py"))
    assert any("application" in path.parts for path in modules)
    assert any("domain" in path.parts for path in modules)
    violations = [issue for path in modules for issue in _imports(path=path, package=package)]
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize(
    "statement",
    [
        "from domain_kernel.widget.infrastructure.database import Reader as Local",
        "from .. import infrastructure",
        "def read():\n    from ..infrastructure import database",
        "if TYPE_CHECKING:\n    import domain_kernel.widget.infrastructure.database",
        "import importlib as lib\nlib.import_module('domain_kernel.widget.infrastructure')",
        "from importlib import import_module as get\nget(name='domain_kernel.x.infrastructure')",
        "from domain_kernel import Client",
        "from domain_kernel.reference_packs.api.packs import ReferencePack, SomethingElse",
        "__import__('domain_kernel.widget.infrastructure.database')",
    ],
)
def test_illegal_edges_and_restoration(tmp_path: Path, statement: str) -> None:
    path = tmp_path / "widget/application/service.py"
    path.parent.mkdir(parents=True)
    valid = "from ..domain import records"
    for source in (valid, statement, valid):
        _ = path.write_text(source)
        issues = _imports(path=path, package=tmp_path)
        assert bool(issues) == (source == statement)


def test_domain_contract_imports_do_not_load_adapters() -> None:
    script = """
import importlib
import sys

modules = (
    "domain_kernel",
    "domain_kernel.shared.application.protocols.unit_of_work_factory",
    "domain_kernel.shared.application.protocols.catalog_transaction",
    "domain_kernel.modeling.domain.identifiers.definition_id",
    "domain_kernel.review.domain.identifiers.review_case_id",
    "domain_kernel.sources.domain.identifiers.source_revision_id",
    "domain_kernel.shared.diagnostics.issue",
    "domain_kernel.shared.errors.domain_kernel_error",
)
for module in modules:
    importlib.import_module(module)

adapters = {
    "aiosqlite", "duckdb", "docling", "linkml_runtime", "openpyxl", "pydantic", "pyshacl", "rdflib",
    "boto3", "botocore", "httpx", "sqlalchemy", "sqlite3", "yaml",
}
loaded = adapters.intersection(sys.modules)
if loaded:
    raise SystemExit(f"adapter modules imported: {sorted(loaded)}")
"""
    # Coverage itself opens SQLite. Keep the import probe uninstrumented.
    environment = os.environ.copy()
    _ = environment.pop("COVERAGE_PROCESS_CONFIG", None)
    _ = environment.pop("COVERAGE_PROCESS_START", None)
    result = subprocess.run(  # noqa: S603 -- isolated interpreter runs this fixed, trusted script.
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        env=environment,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_projection_loader_is_specific_to_detached_operations() -> None:
    bundle = REPOSITORY_ROOT / "src/domain_kernel/modeling/domain/portable/bundle.py"
    tree = ast.parse(bundle.read_text(encoding="utf-8"))
    callers = {
        owner.name
        for owner in ast.walk(tree)
        if isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef))
        for node in ast.walk(owner)
        if isinstance(node, ast.Name) and node.id == "_projection_module"
    }
    assert callers == {"assess_projection", "project"}


@pytest.mark.parametrize("target", ["domain_kernel.interchange", "domain_kernel.bundles"])
def test_detached_exceptions_are_local(tmp_path: Path, target: str) -> None:
    path = tmp_path / "modeling/domain/portable/bundle.py"
    path.parent.mkdir(parents=True)
    _ = path.write_text(f"def other(): return import_module('{target}')")
    assert _imports(path=path, package=tmp_path)
