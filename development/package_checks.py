"""Verify the SDK distribution matrix or the portable notebook archive."""

from __future__ import annotations

import argparse
import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field

from development.installed_package import PackageInstaller
from development.public_api.consumer_checks import InstalledConsumers
from development.public_api.manifest import Contract
from development.public_api.verification import ContractVerifier
from development.tour_checks import TourChecks
from development.wire2.check import check_consumer

_ROOT: Final = Path(__file__).resolve().parents[1]


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtraCheck:
    """Describe the import and behavioral checks for one optional dependency group."""

    module: str | None
    tests: tuple[str, ...]
    requires: tuple[str, ...] = ()


_CHECKS: Final = MappingProxyType(
    {
        # The compatibility extra for staged discovery has no external runtime.
        "discovery-workflow": ExtraCheck(
            module=None,
            tests=(
                "tests/integration/discovery/test_discovery_workflow.py::test_staged_discovery_requires_quoted_evidence_and_replays",
            ),
        ),
        "documents": ExtraCheck(
            module="docling",
            tests=(
                "tests/integration/sources/test_docling_sources.py",
                "tests/integration/sources/test_tabular_sources.py",
            ),
        ),
        "documents-specialty": ExtraCheck(
            module="odfdo",
            requires=("documents",),
            tests=("tests/integration/sources/test_docling_sources.py",),
        ),
        "documents-media": ExtraCheck(
            module="whisper",
            requires=("documents",),
            tests=("tests/integration/sources/test_docling_sources.py",),
        ),
        "inference": ExtraCheck(
            module="litellm",
            tests=("tests/unit/discovery/infrastructure/test_litellm_gateway.py",),
        ),
        "linkml": ExtraCheck(
            module="linkml_runtime",
            tests=("tests/integration/modeling/interchange/test_linkml_projection.py",),
        ),
        "matching": ExtraCheck(
            module="rapidfuzz",
            tests=("tests/integration/reconciliation/test_reconciliation.py",),
        ),
        "ontology": ExtraCheck(
            module="rdflib",
            tests=(
                "tests/integration/modeling/interchange/test_ontology_loading.py",
                "tests/integration/modeling/interchange/test_rdf_projection.py",
            ),
        ),
        "postgres": ExtraCheck(
            module="psycopg",
            tests=("tests/integration/shared/infrastructure/test_postgresql.py",),
        ),
        "s3": ExtraCheck(
            module="boto3",
            tests=(
                "tests/integration/sources/infrastructure/test_remote_adapters.py::test_s3_pages_and_reads_the_inspected_version",
                "tests/integration/sources/infrastructure/test_remote_adapters.py::test_s3_artifact_recovers_only_the_exact_conditional_write",
                "tests/integration/sources/infrastructure/test_remote_adapters.py::test_s3_graph_read_requires_exact_manifest",
            ),
        ),
        "sharepoint": ExtraCheck(
            module="httpx",
            tests=(
                "tests/integration/sources/infrastructure/test_remote_adapters.py::test_graph_download_keeps_credentials_at_graph",
                "tests/integration/sources/infrastructure/test_remote_adapters.py::test_graph_cancellation_releases_the_request_without_closing_borrowed_client",
                "tests/integration/sources/infrastructure/test_remote_adapters.py::test_entra_authentication_uses_the_tenant_and_sanitizes_provider_failures",
            ),
        ),
    }
)


class _Project(BaseModel):
    """Read only the optional dependency groups from the packaging metadata."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, strict=True)
    extras: dict[str, list[str]] = Field(alias="optional-dependencies")


class PackageMatrix:
    """Verify core distributions, individual extras and their combined installation."""

    def __init__(self, installer: PackageInstaller) -> None:
        """Use a single target interpreter for every fresh environment."""
        self._installer: Final = installer

    def verify(self, *, wheel: Path, source: Path, core_only: bool) -> None:
        """Run every selected profile against its own fresh installation."""
        contract = Contract.load(root=_ROOT)
        ContractVerifier(root=_ROOT).check(contract)
        table: object = tomllib.loads((_ROOT / "pyproject.toml").read_text()).get("project")
        if _Project.model_validate(table).extras.keys() != _CHECKS.keys():
            raise ValueError("Add a matrix scenario for every declared runtime extra.")
        if missing := set(contract.runners.values()) - {"core", *_CHECKS}:
            message = f"No package check for installation profile {min(missing)}"
            raise ValueError(message)
        profiles: dict[str, tuple[str, ...]] = {"core-wheel": (), "core-sdist": ()}
        if not core_only:
            if "DK_TEST_POSTGRES_DSN" not in os.environ:
                raise ValueError("Provide a disposable PostgreSQL DSN for the install matrix.")
            for name, check in _CHECKS.items():
                profiles[name] = (*check.requires, name)
            profiles["combined"] = tuple(_CHECKS)
        for profile, extras in profiles.items():
            _ = sys.stdout.write(f"Checking {profile} on Python {self._installer.python}\n")
            _ = sys.stdout.flush()
            with TemporaryDirectory(prefix=f"domain-kernel-{profile}-") as workspace:
                self._verify_profile(
                    workspace=Path(workspace),
                    artifact=source if profile == "core-sdist" else wheel,
                    profile=profile if extras else "core",
                    extras=extras,
                    contract=contract,
                )

    def _verify_profile(
        self,
        *,
        workspace: Path,
        artifact: Path,
        profile: str,
        extras: tuple[str, ...],
        contract: Contract,
    ) -> None:
        package = self._installer.install(
            root=_ROOT,
            workspace=workspace,
            artifact=artifact,
            extras=extras,
            groups=("dev",) if extras else (),
        )
        modules = tuple(
            check.module
            for name, check in _CHECKS.items()
            if check.module is not None and (not extras or name in extras)
        )
        package.check_modules(modules=modules, installed=bool(extras))
        InstalledConsumers(package=package, contract=contract).verify(profile=profile)
        if extras:
            suite = tuple(test for extra in extras for test in _CHECKS[extra].tests)
            if profile == "combined":
                suite += (
                    "tests/integration/modeling/interchange/test_json_schema_projection.py",
                    "tests/integration/modeling/interchange/test_reviewed_projections.py",
                )
            package.run(args=("-m", "pytest", *suite), cwd=_ROOT)
        else:
            check_consumer(package=package)
            package.run(args=(str(_ROOT / "examples/recruitment_quickstart.py"),))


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
    installer = PackageInstaller(python=options.python)
    if options.source is not None:
        if options.resume:
            parser.error("--resume requires --tour")
        PackageMatrix(installer).verify(
            wheel=options.wheel.resolve(),
            source=options.source.resolve(),
            core_only=options.core_only,
        )
    elif options.core_only:
        parser.error("--core-only requires --source")
    elif options.tour is not None:
        TourChecks(installer).verify(
            wheel=options.wheel.resolve(),
            tour=options.tour.resolve(),
            resume=options.resume,
        )


if __name__ == "__main__":
    main()
