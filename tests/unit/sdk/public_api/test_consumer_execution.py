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
        ("pass", "upgrade()", None),
    ],
)
def test_consumer_execution_is_required(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], body: str, entry: str, failure: str | None
) -> None:
    contract = Contract.load(root=REPOSITORY_ROOT)
    planned = dict(contract.planned)
    upgrade = planned.pop("pack_upgrade")
    journey = Journey(
        primary="Model.propose_reference_pack_change",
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
    assert programs == {"packs": ("upgrade",)}
    package = InstalledPackage(workspace=tmp_path, python="3.13", executable=Path(sys.executable))
    script = tmp_path / "packs.py"
    _ = script.write_text(
        f"def upgrade() -> None:\n    {body}\nif __name__ == '__main__':\n    {entry}\n"
    )
    runner = InstalledConsumers(package=package, contract=promoted)
    if failure is None:
        runner.execute(programs)
        assert (tmp_path / "packs").is_dir()
    else:
        with pytest.raises(subprocess.CalledProcessError):
            runner.execute(programs)
        assert failure in capfd.readouterr().err
