"""Verify exact built SDK distributions and the portable guide in isolated environments."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from development.public_api.manifest import Contract
from development.public_api.verification import verify
from development.tour_distribution import unpack_tour_archive
from examples.notebooks.originals import MANUFACTURING_ENV

if TYPE_CHECKING:
    from collections.abc import Sequence

_ROOT = Path(__file__).resolve().parents[1]
_CHECKS = {
    "discovery-workflow": (
        None,  # Existing setup commands may select this dependency-free compatibility extra.
        "tests/integration/discovery/test_discovery_workflow.py::test_staged_discovery_requires_quoted_evidence_and_replays",
    ),
    "documents": (
        "docling",
        "tests/integration/sources/test_docling_sources.py",
        "tests/integration/sources/test_tabular_sources.py",
    ),
    "documents-specialty": ("odfdo", "tests/integration/sources/test_docling_sources.py"),
    "documents-media": ("whisper", "tests/integration/sources/test_docling_sources.py"),
    "inference": ("litellm", "tests/unit/discovery/infrastructure/test_litellm_gateway.py"),
    "linkml": (
        "linkml_runtime",
        "tests/integration/modeling/interchange/test_linkml_projection.py",
    ),
    "matching": ("rapidfuzz", "tests/integration/reconciliation/test_reconciliation.py"),
    "ontology": ("rdflib", "tests/integration/modeling/interchange/test_ontology_loading.py"),
    "postgres": ("psycopg", "tests/integration/shared/infrastructure/test_postgresql.py"),
    "s3": (
        "boto3",
        "tests/integration/sources/infrastructure/test_remote_adapters.py::test_s3_pages_and_reads_the_inspected_version",
        "tests/integration/sources/infrastructure/test_remote_adapters.py::test_s3_artifact_recovers_only_the_exact_conditional_write",
    ),
    "sharepoint": (
        "httpx",
        "tests/integration/sources/infrastructure/test_remote_adapters.py::test_graph_download_keeps_credentials_at_graph",
        "tests/integration/sources/infrastructure/test_remote_adapters.py::test_graph_cancellation_releases_the_request_without_closing_borrowed_client",
        "tests/integration/sources/infrastructure/test_remote_adapters.py::test_entra_authentication_uses_the_tenant_and_sanitizes_provider_failures",
    ),
}
_SMOKE = """
import sys
from importlib.metadata import metadata
from importlib.resources import files
from importlib.util import find_spec
from pathlib import Path
import domain_kernel

package = files("domain_kernel")
assert Path(domain_kernel.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert package.joinpath("py.typed").is_file()
assert metadata("domain-kernel")["License-Expression"] == "Apache-2.0"
assert metadata("domain-kernel")["Requires-Python"] == ">=3.13"
mode, *modules = sys.argv[1:]
for module in modules:
    assert module not in sys.modules, module
    try:
        available = find_spec(module) is not None
    except ModuleNotFoundError:
        if mode == "installed":
            raise
        available = False
    assert available == (mode == "installed"), module
"""
_API = _ROOT / "development/public_api"
_INVENTORY = """
import sys
from pathlib import Path
import domain_kernel as dk

Path("installed.txt").write_text(str(Path(dk.__file__).resolve().parent))
expected = set(sys.argv[1:])
assert set(dk.__all__) == expected
assert not hasattr(dk, "hello")
for name in expected:
    symbol = getattr(dk, name)
    assert symbol is not None, name
    if isinstance(symbol,type):
        assert symbol.__name__ == name, name
"""


def _run(*, args: Sequence[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    _ = subprocess.run(args, cwd=cwd, env=env, check=True)  # noqa: S603 -- fixed local commands


def _tool(*, name: str) -> str:
    tool = shutil.which(name)
    if tool is None:
        message = f"Install {name} before checking the packaged SDK."
        raise ValueError(message)
    return tool


def _install(  # noqa: PLR0913 -- independent setup inputs shared by the matrix and tour
    *,
    root: Path,
    environment: Path,
    artifact: Path,
    python: str,
    groups: Sequence[str] = (),
    extras: Sequence[str] = (),
) -> Path:
    uv = _tool(name="uv")
    sync = [
        uv,
        "sync",
        "--locked",
        "--no-install-project",
        "--no-default-groups",
        "--python",
        python,
    ]
    for group in groups:
        sync.extend(("--group", group))
    for extra in extras:
        sync.extend(("--extra", extra))
    _run(args=sync, cwd=root, env={**os.environ, "UV_PROJECT_ENVIRONMENT": str(environment)})
    executable = environment / "bin/python"
    _run(
        args=[uv, "pip", "install", "--no-deps", "--python", str(executable), str(artifact)],
        cwd=root,
    )
    return executable


class _Position(BaseModel):
    line: int


class _Range(BaseModel):
    start: _Position


class _Diagnostic(BaseModel):
    rule: str = ""
    range: _Range


class _Report(BaseModel):
    diagnostics: list[_Diagnostic] = Field(alias="generalDiagnostics")


def _check_types(*, runtime: Path, folder: Path, python: str, core: bool) -> None:
    consumers = _API / "consumers"
    files = sorted(consumers.glob("*.py")) if core else [consumers / "consumption.py"]
    for source in files:
        _ = shutil.copy(source, folder)
    config = {
        "include": [file.name for file in files],
        "typeCheckingMode": "all",
        "pythonVersion": python,
    }
    _ = (folder / "pyrightconfig.json").write_text(json.dumps(config), encoding="utf-8")
    command = [
        sys.executable,
        "-m",
        "basedpyright",
        "--project",
        str(folder),
        "--pythonpath",
        str(runtime),
    ]
    _run(args=command, cwd=folder)
    if not core:
        return
    invalid = folder / "invalid.py"
    _ = shutil.copy(consumers / "invalid.txt", invalid)
    result = subprocess.run(  # noqa: S603 -- fixed checker and disposable fixture
        [*command, "--outputjson", str(invalid)],
        cwd=folder,
        capture_output=True,
        check=False,
    )
    report = _Report.model_validate_json(result.stdout)
    expected = {
        i
        for i, line in enumerate(invalid.read_text().splitlines())
        if line.strip().startswith("_ =")
    }
    rejected = {
        d.range.start.line
        for d in report.diagnostics
        if d.rule in {"reportCallIssue", "reportArgumentType", "reportGeneralTypeIssues"}
    }
    if result.returncode != 1 or expected != rejected:
        message = f"Invalid call diagnostics differ {expected ^ rejected} {result.stdout.decode()}"
        raise RuntimeError(message)
    _ = sys.stdout.write(f"Rejected {len(rejected)} invalid SDK calls.\n")


def _exercise_promotion(*, folder: Path) -> None:
    """Replay one already exercised method as a future addition in a disposable contract."""
    installed = Path((folder / "installed.txt").read_text())
    if not installed.is_relative_to((folder / "environment").resolve()):
        raise RuntimeError("The consumer did not import the installed distribution")
    scratch = folder / "promotion"
    _ = shutil.copytree(
        installed, scratch / "src/domain_kernel", ignore=shutil.ignore_patterns("__pycache__")
    )
    target = scratch / "development/public_api"
    _ = shutil.copytree(_API, target, ignore=shutil.ignore_patterns("__pycache__"))
    example = target / "manifest.toml"
    original = example.read_text()
    _ = example.write_text(
        original
        + "\n[planned.catalog_demo]\nowner = 74\n"
        + 'consumer = "core.projects"\ntarget = "Client.list_projects"\n'
    )
    verify(root=scratch)
    entry = (
        '\n[journeys.catalog_demo]\nprimary = "Client.list_projects"\n'
        'consumer = "core.projects"\nlifecycle = "Read a detached page"\nerrors = []\n'
    )
    _ = example.write_text(original + entry.replace("core.projects", "core.review"))
    try:
        verify(root=scratch)
    except ValueError as error:
        if "missing installed consumer core.review for Client.list_projects" not in str(error):
            raise
    else:
        raise RuntimeError("A consumer for an unrelated operation satisfied promotion")
    _ = example.write_text(original + entry)
    verify(root=scratch)
    _ = sys.stdout.write(
        "Promotion verified against installed Client.list_projects and core.projects.\n"
    )


def _check_core(*, runtime: Path, folder: Path) -> None:
    contract = Contract.load(root=_ROOT)
    for stage in (
        "",
        "DefinitionId,ModelKind",
        "ClientConfiguration",
        "ClientIntegrations,SourceReader,FormatParser,OriginalStore,ArtifactStore,SemanticValidator,ModelGateway",
        "OntologyReasoner,ReasoningRequest,ReasoningResult,reason_ontology",
    ):
        _run(args=[str(runtime), "-I", str(_API / "isolation.py"), stage], cwd=folder)
    _run(args=[str(runtime), "-I", "-c", _INVENTORY, *contract.names], cwd=folder)
    _run(args=[str(runtime), "-I", str(folder / "extensions.py")], cwd=folder)
    producer = folder / "producer"
    producer.mkdir()
    _run(args=[str(runtime), "-I", str(folder / "core.py")], cwd=producer)
    payload = producer / "release.json"
    digest = "sha256:" + hashlib.sha256(payload.read_bytes()).hexdigest()
    reader = folder / "reader"
    reader.mkdir()
    _ = shutil.copy(payload, reader)
    _run(args=[str(runtime), "-I", str(folder / "consumption.py"), digest], cwd=reader)
    if set(reader.iterdir()) != {reader / payload.name}:
        raise RuntimeError("Detached consumption wrote workspace files")
    _exercise_promotion(folder=folder)
    _ = sys.stdout.write(
        f"Verified {len(contract.names)} exports, host extensions, modeling and consumption.\n"
    )


def _verify_profile(*, folder: Path, artifact: Path, python: str, extras: tuple[str, ...]) -> None:
    runtime = _install(
        root=_ROOT,
        environment=folder / "environment",
        artifact=artifact,
        python=python,
        groups=("dev",) if extras else (),
        extras=extras,
    )
    modules = [
        module
        for name, (module, *_) in _CHECKS.items()
        if module is not None and (not extras or name in extras)
    ]
    _run(
        args=[str(runtime), "-I", "-c", _SMOKE, "installed" if extras else "absent", *modules],
        cwd=folder,
    )
    _check_types(runtime=runtime, folder=folder, python=python, core=not extras)
    if extras:
        suite = [test for extra in extras for test in _CHECKS[extra][1:]]
        _run(args=[str(runtime), "-m", "pytest", *suite], cwd=_ROOT)
    else:
        _check_core(runtime=runtime, folder=folder)
        _run(args=[str(runtime), str(_ROOT / "examples/recruitment_quickstart.py")], cwd=folder)


class _Project(BaseModel):
    extras: dict[str, list[str]] = Field(alias="optional-dependencies")


def _verify_matrix(*, wheel: Path, source: Path, python: str, core_only: bool = False) -> None:
    verify(root=_ROOT)
    table: object = tomllib.loads((_ROOT / "pyproject.toml").read_text()).get("project")
    project = _Project.model_validate(table)
    if project.extras.keys() != _CHECKS.keys():
        raise ValueError("Add a matrix scenario for every declared runtime extra.")
    if not core_only and "DK_TEST_POSTGRES_DSN" not in os.environ:
        raise ValueError("Provide a disposable PostgreSQL DSN for the install matrix.")
    profiles: dict[str, tuple[str, ...]] = {
        "core-wheel": (),
        "core-sdist": (),
        **{name: (name,) for name in _CHECKS},
    }
    for name in ("documents-specialty", "documents-media"):
        profiles[name] = ("documents", name)
    profiles["combined"] = tuple(_CHECKS)
    for profile, extras in profiles.items():
        if extras and core_only:
            continue
        _ = sys.stdout.write(f"Checking {profile} on Python {python}\n")
        _ = sys.stdout.flush()
        with TemporaryDirectory(prefix=f"domain-kernel-{profile}-") as workspace:
            _verify_profile(
                folder=Path(workspace),
                artifact=source if profile == "core-sdist" else wheel,
                python=python,
                extras=extras,
            )


def _verify_tour(*, wheel: Path, tour: Path, python: str, resume: bool) -> None:
    with TemporaryDirectory(prefix="domain-kernel-packaged-tour-") as workspace:
        root = Path(workspace)
        unpack_tour_archive(source=tour, destination=root)
        extras = ["documents", "ontology"]
        if "DOMAIN_KERNEL_TOUR_POSTGRES_DSN" in os.environ:
            extras.append("postgres")
        if MANUFACTURING_ENV in os.environ:
            extras.append("linkml")
        runtime = _install(
            root=root,
            environment=root / ".venv",
            artifact=wheel,
            python=python,
            groups=("notebook",),
            extras=extras,
        )
        _run(args=[str(runtime), "-I", "-c", _SMOKE, "installed"], cwd=root)
        _run(args=[str(runtime), "-m", "examples.recruitment_quickstart"], cwd=root)
        if "DOMAIN_KERNEL_TOUR_POSTGRES_DSN" in os.environ:
            _run(
                args=[str(runtime), "-m", "examples.notebooks.postgres_tour", "--verify"],
                cwd=root,
            )
        if originals := os.environ.get(MANUFACTURING_ENV):
            delivery = root / "manufacturing-delivery"
            _run(
                args=[
                    str(runtime),
                    "-m",
                    "examples.manufacturing_quickstart",
                    "--originals",
                    originals,
                    "--output",
                    str(delivery),
                ],
                cwd=root,
            )
            _run(
                args=[
                    str(runtime),
                    "-m",
                    "examples.embedding_acceptance",
                    "--delivery",
                    str(delivery),
                ],
                cwd=root,
            )
        _run(
            args=[
                str(runtime),
                str(root / "tests/support/notebook/tour.py"),
                *(("--verify-resume",) if resume else ()),
            ],
            cwd=root,
            env={
                **os.environ,
                "PYTHONPATH": str(root),
                "DK_TOUR_INSTALLED_SDK_PREFIX": str(root / ".venv"),
            },
        )


class _Options(argparse.Namespace):
    python: str = ""
    wheel: Path = Path()
    source: Path | None = None
    tour: Path | None = None
    resume: bool = False
    core_only: bool = False


def main() -> None:
    """Check the extra matrix or execute the guide from its portable archive."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--python", required=True, choices=("3.13", "3.14"))
    _ = parser.add_argument("--wheel", required=True, type=Path)
    check = parser.add_mutually_exclusive_group(required=True)
    _ = check.add_argument("--source", type=Path)
    _ = check.add_argument("--tour", type=Path)
    _ = parser.add_argument("--resume", action="store_true")
    _ = parser.add_argument(
        "--core-only",
        action="store_true",
        help="Verify core wheel and sdist without a database service.",
    )
    options = parser.parse_args(namespace=_Options())
    if options.source is not None:
        _verify_matrix(
            wheel=options.wheel.resolve(),
            source=options.source.resolve(),
            python=options.python,
            core_only=options.core_only,
        )
    elif options.core_only:
        parser.error("--core-only requires --source")
    elif options.tour is not None:
        _verify_tour(
            wheel=options.wheel.resolve(),
            tour=options.tour.resolve(),
            python=options.python,
            resume=options.resume,
        )


if __name__ == "__main__":
    main()
