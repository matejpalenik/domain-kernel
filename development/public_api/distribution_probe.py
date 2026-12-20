"""Check a distribution from inside its fresh environment, without importing tooling."""

from __future__ import annotations

import sys
from importlib.metadata import metadata
from importlib.util import find_spec
from pathlib import Path

import domain_kernel as dk


class DistributionProbe:
    """Check the origin and advertised capabilities of an isolated installation."""

    @staticmethod
    def package_directory() -> Path:
        """Verify package origin, typing support and distribution metadata."""
        directory = Path(dk.__file__).resolve().parent
        if not directory.is_relative_to(Path(sys.prefix).resolve()):
            raise RuntimeError("The consumer did not import the installed distribution")
        if not (directory / "py.typed").is_file():
            raise RuntimeError("Installed SDK lacks py.typed")
        info = metadata("domain-kernel")
        if info["License-Expression"] != "Apache-2.0" or info["Requires-Python"] != ">=3.13":
            raise RuntimeError("Unexpected license or Python requirement")
        return directory

    @staticmethod
    def check_modules(*, modules: list[str], installed: bool) -> None:
        """Ensure selected extras are available only on demand."""
        for module in modules:
            if module in sys.modules:
                message = f"Core import loaded {module}"
                raise RuntimeError(message)
            if (find_spec(module) is not None) != installed:
                message = f"Unexpected installation state for {module}"
                raise RuntimeError(message)

    @staticmethod
    def check_exports(names: list[str]) -> None:
        """Resolve the reviewed root, including lazy exports."""
        if sorted(dk.__all__) != sorted(names) or hasattr(dk, "hello"):
            raise RuntimeError("Installed root differs from the compatibility manifest")
        if dk.DomainModelBundle.__module__ != "domain_kernel.modeling.domain.portable.bundle":
            raise RuntimeError("The installed root does not expose the verified portable reader")
        for name in names:
            symbol: object = getattr(dk, name, None)
            if symbol is None or (isinstance(symbol, type) and symbol.__name__ != name):
                message = f"Invalid installed identity for {name}"
                raise RuntimeError(message)


if __name__ == "__main__":
    package = DistributionProbe.package_directory()
    mode, *items = sys.argv[1:]
    match mode:
        case "installed" | "absent":
            DistributionProbe.check_modules(modules=items, installed=mode == "installed")
        case "exports":
            DistributionProbe.check_exports(items)
            _ = sys.stdout.write(str(package))
        case _:
            raise ValueError("Expected installed, absent or exports")
