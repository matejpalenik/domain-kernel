"""Check the exact consumer programs executed against each installed profile."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Final

from pydantic import AliasPath, BaseModel, ConfigDict, Field

from development.public_api.manifest import Contract, Journey, Planned
from development.public_api.verification import ContractVerifier

if TYPE_CHECKING:
    from development.installed_package import InstalledPackage

_API: Final = Path(__file__).resolve().parent
_STAGES: Final = (
    "",
    "DefinitionId,ModelKind",
    "ClientConfiguration",
    "ClientIntegrations,SourceReader,FormatParser,OriginalStore,ArtifactStore,SemanticValidator,ModelGateway",
    "OntologyReasoner,ReasoningRequest,ReasoningResult,reason_ontology",
)


class _Diagnostic(BaseModel):
    """Read the fields relevant to call rejection from BasedPyright's external report."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, strict=True)
    rule: str = ""
    line: int = Field(validation_alias=AliasPath("range", "start", "line"))


class _Report(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, strict=True)
    diagnostics: tuple[_Diagnostic, ...] = Field(alias="generalDiagnostics")


class ConsumerTyping:
    """Check copied examples with the installed interpreter and no checkout import path."""

    def __init__(self, package: InstalledPackage, *, directory: Path = _API / "consumers") -> None:
        """Point the host checker at the installed Python interpreter."""
        self._directory: Final = directory
        self._package: Final = package
        self._command: Final = (
            sys.executable,
            "-m",
            "basedpyright",
            "--project",
            str(package.workspace),
            "--pythonpath",
            str(package.executable),
        )

    def check(self, modules: tuple[str, ...]) -> None:
        """Copy the selected scripts and check their calls against installed annotations."""
        files = [f"{module}.py" for module in modules]
        workspace = self._package.workspace
        for filename in files:
            _ = shutil.copy(self._directory / filename, workspace)
        config = {
            "include": files,
            "typeCheckingMode": "all",
            "pythonVersion": self._package.python,
        }
        _ = (workspace / "pyrightconfig.json").write_text(json.dumps(config), encoding="utf-8")
        _ = subprocess.run(self._command, cwd=workspace, check=True)  # noqa: S603 -- fixed checker

    def check_rejections(self) -> None:
        """Require a call diagnostic on every deliberately invalid line."""
        workspace = self._package.workspace
        invalid = workspace / "invalid.py"
        _ = shutil.copy(self._directory / "invalid.txt", invalid)
        result = subprocess.run(  # noqa: S603 -- fixed checker and disposable fixture
            [*self._command, "--outputjson", invalid],
            cwd=workspace,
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
            diagnostic.line
            for diagnostic in report.diagnostics
            if diagnostic.rule
            in {"reportCallIssue", "reportArgumentType", "reportGeneralTypeIssues"}
        }
        if result.returncode != 1 or not expected or expected != rejected:
            message = (
                f"Invalid call diagnostics differ {expected ^ rejected} {result.stdout.decode()}"
            )
            raise RuntimeError(message)
        _ = sys.stdout.write(f"Rejected {len(rejected)} invalid SDK calls.\n")


class InstalledConsumers:
    """Execute every registered consumer and preserve the detached release handoff."""

    def __init__(self, *, package: InstalledPackage, contract: Contract) -> None:
        """Pair the artifact under test with its reviewed scenario inventory."""
        self._package: Final = package
        self._contract: Final = contract

    def verify(self, *, profile: str) -> None:
        """Type-check the same programs that must run successfully for this installation."""
        programs = self._contract.consumers_for(profile=profile)
        checker = ConsumerTyping(self._package)
        # Every extra also checks that the standalone bundle reader still type-checks.
        checker.check(tuple(sorted({*programs, "consumption"})))
        if profile == "core":
            checker.check_rejections()
            for stage in _STAGES:
                self._package.run(args=("-I", str(_API / "isolation.py"), stage))
        self.execute(programs)
        if profile == "core":
            installed = self._package.check_exports(tuple(self._contract.names))
            PromotionCheck(contract=self._contract).verify(
                installed=installed, scratch=self._package.workspace / "promotion"
            )
            count = len(self._contract.names)
            _ = sys.stdout.write(
                f"Verified {count} exports, host extensions, modeling and consumption.\n"
            )

    def execute(self, programs: dict[str, tuple[Journey, ...]]) -> None:
        """Run scripts in separate directories, with the bundle reader last."""
        for module, journeys in sorted(programs.items(), key=lambda item: item[0] == "consumption"):
            folder = self._package.workspace / module
            folder.mkdir()
            arguments = self._deliver(folder) if module in {"consumption", "exchange"} else ()
            self._package.run(
                args=(
                    "-I",
                    str(_API / "consumer_probe.py"),
                    str(self._package.workspace / f"{module}.py"),
                    ",".join(f"{route.consumer}:{route.primary}" for route in journeys),
                    *arguments,
                ),
                cwd=folder,
            )
            if module in {"consumption", "exchange"} and set(folder.iterdir()) != {
                folder / "release.json"
            }:
                raise RuntimeError("Detached consumption wrote workspace files")
            completed = ", ".join(sorted({route.consumer for route in journeys}))
            _ = sys.stdout.write(f"Executed installed consumers {completed}\n")

    def _deliver(self, reader: Path) -> tuple[str]:
        payload = self._package.workspace / "core/release.json"
        digest = "sha256:" + hashlib.sha256(payload.read_bytes()).hexdigest()
        _ = shutil.copy(payload, reader)
        return (digest,)


class PromotionCheck:
    """Replay a verified catalog lookup as a planned and then implemented journey."""

    def __init__(self, *, contract: Contract) -> None:
        """Use the reviewed contract as the baseline for the disposable exercise."""
        self._contract: Final = contract

    def verify(self, *, installed: Path, scratch: Path) -> None:
        """Compare installed declarations with an isolated contract after execution."""
        _ = shutil.copytree(installed, scratch / "src/domain_kernel")
        _ = shutil.copytree(_API / "consumers", scratch / "development/public_api/consumers")
        verifier = ContractVerifier(root=scratch)
        verifier.check(self._contract)
        # Temporarily demote the task using core.projects so its evidence is reserved.
        journeys = dict(self._contract.journeys)
        setup = journeys.pop("setup")
        lookup = Planned(owner=74, consumer=setup.consumer, target="Client.list_projects")
        data = self._contract.model_dump()
        verifier.check(
            Contract.model_validate(
                {
                    **data,
                    "journeys": journeys,
                    "planned": {**self._contract.planned, "catalog_demo": lookup},
                }
            )
        )
        wrong = self._promote(consumer="core.review", operation=lookup.target)
        try:
            verifier.check(wrong)
        except ValueError as error:
            if "missing installed consumer core.review for Client.list_projects" not in str(error):
                raise
        else:
            raise RuntimeError("A consumer for an unrelated operation satisfied promotion")
        verifier.check(self._promote(consumer=lookup.consumer, operation=lookup.target))
        _ = sys.stdout.write(
            "Promotion verified against installed Client.list_projects and core.projects.\n"
        )

    def _promote(self, *, consumer: str, operation: str) -> Contract:
        journeys = dict(self._contract.journeys)
        del journeys["setup"]
        journeys["catalog_demo"] = Journey(
            consumer=consumer, primary=operation, lifecycle="Read a detached page", errors=[]
        )
        return Contract.model_validate({**self._contract.model_dump(), "journeys": journeys})
