"""Exercise registered consumers through the installed package runner."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from development.installed_package import InstalledPackage
from development.public_api.consumer_checks import InstalledConsumers
from development.public_api.manifest import Contract, Journey
from tests.support.repository_root import REPOSITORY_ROOT


@pytest.mark.parametrize(
    ("body", "entry", "failure"),
    [
        ("raise RuntimeError('failed consumer')", "upgrade()", "failed consumer"),
        ("pass", "if False: upgrade()", "Unexecuted installed consumer packs.upgrade"),
        (
            "if False: dk.ReferencePack.get_json_schema()",
            "upgrade()",
            "packs.upgrade did not call ReferencePack.get_json_schema",
        ),
        (
            "dk.DomainModelBundle.get_json_schema()",
            "dk.ReferencePack.get_json_schema(); upgrade()",
            "packs.upgrade did not call ReferencePack.get_json_schema",
        ),
        ("dk.ReferencePack.get_json_schema()", "upgrade()", None),
    ],
)
def test_consumer_execution_is_required(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], body: str, entry: str, failure: str | None
) -> None:
    contract = Contract.load(root=REPOSITORY_ROOT)
    planned = dict(contract.planned)
    upgrade = planned.pop("pack_upgrade")
    journey = Journey(
        primary="ReferencePack.get_json_schema",
        consumer=upgrade.consumer,
        profile="ontology",
        lifecycle="Exercise the new consumer in its declared profile",
        errors=[],
    )
    promoted = Contract.model_validate(
        {
            **contract.model_dump(),
            "planned": planned,
            "runners": {**contract.runners, "packs": "ontology"},
            "journeys": {**contract.journeys, "pack_upgrade": journey},
        }
    )
    assert "packs" not in promoted.consumers_for(profile="core")
    programs = promoted.consumers_for(profile="ontology")
    assert programs == {"packs": (journey,)}
    package = InstalledPackage(workspace=tmp_path, python="3.13", executable=Path(sys.executable))
    script = tmp_path / "packs.py"
    _ = script.write_text(
        f"""import domain_kernel as dk

def upgrade() -> None:
    {body}

if __name__ == '__main__':
    {entry}
"""
    )
    runner = InstalledConsumers(package=package, contract=promoted)
    if failure is None:
        runner.execute(programs)
        assert (tmp_path / "packs").is_dir()
    else:
        with pytest.raises(subprocess.CalledProcessError):
            runner.execute(programs)
        assert failure in capfd.readouterr().err


def test_shared_scenario_must_call_each_operation_directly(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    contract = Contract.load(root=REPOSITORY_ROOT)
    setup = contract.journeys["setup"]
    extensions = Journey.model_validate(
        {**contract.journeys["extensions"].model_dump(), "consumer": setup.consumer}
    )
    combined = Contract.model_validate(
        {**contract.model_dump(), "journeys": {**contract.journeys, "extensions": extensions}}
    )
    package = InstalledPackage(workspace=tmp_path, python="3.13", executable=Path(sys.executable))
    # Client creates default integrations internally. That cannot qualify the host scenario.
    _ = (tmp_path / "core.py").write_text(
        """import domain_kernel as dk

def projects() -> None:
    dk.Client()

if __name__ == "__main__":
    projects()
"""
    )
    runner = InstalledConsumers(package=package, contract=combined)

    programs = combined.consumers_for(profile="core")
    shared = tuple(route for route in programs["core"] if route.consumer == setup.consumer)
    assert shared == (setup, extensions)
    with pytest.raises(subprocess.CalledProcessError):
        runner.execute({"core": shared})
    assert "core.projects did not call ClientIntegrations" in capfd.readouterr().err


@pytest.mark.parametrize("operation", ["PDF", "PDF.__init__", "PDF.resolved_location"])
@pytest.mark.parametrize("descriptor", ["CSV", "PDF"])
def test_shared_implementation_requires_the_declared_receiver(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], operation: str, descriptor: str
) -> None:
    package = InstalledPackage(workspace=tmp_path, python="3.13", executable=Path(sys.executable))
    runner = InstalledConsumers(package=package, contract=Contract.load(root=REPOSITORY_ROOT))
    journey = Journey(
        primary=operation,
        consumer="documents.inspect",
        lifecycle="Resolve the PDF path.",
        errors=[],
    )
    _ = (tmp_path / "documents.py").write_text(
        f"""import domain_kernel as dk

def inspect() -> None:
    if False:
        dk.PDF(path="unreachable.pdf").resolved_location()
    dk.{descriptor}(path="input").resolved_location()

if __name__ == "__main__":
    inspect()
"""
    )

    if descriptor == "PDF":
        runner.execute({"documents": (journey,)})
    else:
        with pytest.raises(subprocess.CalledProcessError):
            runner.execute({"documents": (journey,)})
        assert f"documents.inspect did not call {operation}" in capfd.readouterr().err
