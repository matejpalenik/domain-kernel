"""Verify the offline notebook and its examples from the unpacked tour archive."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Final

from development.tour_distribution import unpack_tour_archive
from examples.notebooks.originals import MANUFACTURING_ENV

if TYPE_CHECKING:
    from development.installed_package import InstalledPackage, PackageInstaller


class TourChecks:
    """Run the reader-facing recipes using the shipped lockfile and installed SDK."""

    def __init__(self, installer: PackageInstaller) -> None:
        """Use the package installer with the tour archive as its project root."""
        self._installer: Final = installer

    def verify(self, *, wheel: Path, tour: Path, resume: bool) -> None:
        """Exercise the portable archive and all configured offline recipes."""
        postgres = "DOMAIN_KERNEL_TOUR_POSTGRES_DSN" in os.environ
        originals = os.environ.get(MANUFACTURING_ENV)
        extras = ["documents", "ontology"]
        if postgres:
            extras.append("postgres")
        if originals:
            extras.append("linkml")
        with TemporaryDirectory(prefix="domain-kernel-packaged-tour-") as workspace:
            root = Path(workspace)
            unpack_tour_archive(source=tour, destination=root)
            package = self._installer.install(
                root=root,
                workspace=root,
                artifact=wheel,
                groups=("notebook",),
                extras=tuple(extras),
            )
            package.check_modules(modules=(), installed=True)
            package.run(args=("-m", "examples.recruitment_quickstart"))
            if postgres:
                package.run(args=("-m", "examples.notebooks.postgres_tour", "--verify"))
            if originals:
                self._verify_manufacturing(package=package, originals=originals)
            # The notebook kernel needs the unpacked examples on its import path.
            package.run(
                args=(
                    str(root / "tests/support/notebook/tour.py"),
                    *(("--verify-resume",) if resume else ()),
                ),
                env={
                    **os.environ,
                    "PYTHONPATH": str(root),
                    "DK_TOUR_INSTALLED_SDK_PREFIX": str(root / ".venv"),
                },
            )

    @staticmethod
    def _verify_manufacturing(*, package: InstalledPackage, originals: str) -> None:
        delivery = str(package.workspace / "manufacturing-delivery")
        package.run(
            args=(
                "-m",
                "examples.manufacturing_quickstart",
                "--originals",
                originals,
                "--output",
                delivery,
            )
        )
        package.run(args=("-m", "examples.embedding_acceptance", "--delivery", delivery))
