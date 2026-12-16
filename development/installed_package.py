"""Install an exact distribution into a caller-owned temporary workspace."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Final

_PROBE: Final = Path(__file__).parent / "public_api/distribution_probe.py"


@dataclass(frozen=True, slots=True, kw_only=True)
class InstalledPackage:
    """Run isolated Python processes against a single installation."""

    workspace: Path
    python: str
    executable: Path

    def run(
        self,
        *,
        args: tuple[str, ...],
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        """Propagate the installed application's exit status and diagnostics."""
        _ = subprocess.run(  # noqa: S603 -- arguments come from the reviewed package checks
            [self.executable, *args], cwd=cwd or self.workspace, env=env, check=True
        )

    def check_modules(self, *, modules: tuple[str, ...], installed: bool) -> None:
        """Verify typing metadata, import origin and optional dependency availability."""
        mode = "installed" if installed else "absent"
        self.run(args=("-I", str(_PROBE), mode, *modules))

    def check_exports(self, names: tuple[str, ...]) -> Path:
        """Return the verified installed source tree for contract comparison."""
        result = subprocess.run(  # noqa: S603 -- fixed probe and reviewed export names
            [self.executable, "-I", _PROBE, "exports", *names],
            cwd=self.workspace,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        )
        return Path(result.stdout)


class PackageInstaller:
    """Prepare locked dependencies with uv before installing the supplied artifact."""

    def __init__(self, *, python: str) -> None:
        """Resolve the locked environment installer once for all profiles."""
        uv = shutil.which("uv")
        if uv is None:
            raise RuntimeError("Install uv before checking the packaged SDK")
        self._uv: Final = uv
        self.python: Final = python

    def install(
        self,
        *,
        root: Path,
        workspace: Path,
        artifact: Path,
        extras: tuple[str, ...],
        groups: tuple[str, ...] = (),
    ) -> InstalledPackage:
        """Keep the caller's checkout out of the verified environment."""
        environment_dir = workspace / ".venv"
        package = InstalledPackage(
            workspace=workspace, python=self.python, executable=environment_dir / "bin/python"
        )
        sync = [
            self._uv,
            "sync",
            "--locked",
            "--no-install-project",
            "--no-default-groups",
            "--python",
            self.python,
        ]
        for group in groups:
            sync.extend(("--group", group))
        for extra in extras:
            sync.extend(("--extra", extra))
        environment = os.environ.copy()
        _ = environment.pop("VIRTUAL_ENV", None)
        environment["UV_PROJECT_ENVIRONMENT"] = str(environment_dir)
        _ = subprocess.run(  # noqa: S603 -- fixed uv command and reviewed profiles
            sync,
            cwd=root,
            env=environment,
            check=True,
        )
        _ = subprocess.run(  # noqa: S603 -- install only the supplied local artifact
            [self._uv, "pip", "install", "--no-deps", "--python", package.executable, artifact],
            cwd=root,
            check=True,
        )
        return package
