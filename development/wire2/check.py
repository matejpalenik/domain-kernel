"""Run the independent wire 2.0 consumer against the installed core distribution."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from development.installed_package import InstalledPackage
from development.public_api.consumer_checks import ConsumerTyping

_HERE: Final = Path(__file__).resolve().parent
_ROOT: Final = _HERE.parents[1]
_FIXTURES: Final = _ROOT / "tests/integration/modeling/fixtures"


def check_consumer(*, package: InstalledPackage) -> None:
    """Check trusted fixtures and unsupported inputs in a detached process."""
    workspace = package.workspace
    scripts = workspace / "scripts"
    scripts.mkdir()
    _ = shutil.copyfile(_HERE / "consumer.py.in", scripts / "consumer.py")
    _ = shutil.copyfile(_HERE / "invalid.txt", scripts / "invalid.txt")
    typing = ConsumerTyping(package, directory=scripts)
    typing.check(("consumer",))
    typing.check_rejections()
    for path in (
        *(_FIXTURES / "wire2" / f"{name}.json" for name in ("authored", "connected", "charges")),
        *_FIXTURES.glob("published*.json"),
    ):
        _ = shutil.copy(path, workspace)
    package.run(args=("-I", "consumer.py"), env={})
