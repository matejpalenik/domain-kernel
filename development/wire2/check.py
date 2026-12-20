"""Build the disposable, reader-only DK1-008 wheel and run external core consumers."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from development.installed_package import PackageInstaller
from development.public_api.consumer_checks import ConsumerTyping

_HERE: Final = Path(__file__).resolve().parent
_ROOT: Final = _HERE.parents[1]
_FIXTURES: Final = _ROOT / "tests/integration/modeling/fixtures"
_EXCLUSION: Final = """source-exclude = [
    "src/domain_kernel/modeling/application/portable/**",
    "src/domain_kernel/modeling/domain/portable/**",
]"""
_ENTRY: Final = """from domain_kernel.modeling.domain.bundle_validation import BundleValidation
from domain_kernel.modeling.application.portable.bundle import (
    DomainModelBundle, require_valid_bundle, validate_bundle,
)
__all__ = ["BundleValidation", "DomainModelBundle", "require_valid_bundle", "validate_bundle"]
"""


def _build(directory: Path) -> Path:
    uv = shutil.which("uv")
    git = shutil.which("git")
    if not uv or not git:
        raise RuntimeError("The qualification build needs uv and Git")
    revision = subprocess.check_output(  # noqa: S603 - Fixed local revision query.
        [git, "rev-parse", "HEAD"], cwd=_ROOT, text=True
    ).strip()
    stage = directory / "stage"
    _ = shutil.copytree(
        _ROOT / "src", stage / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    for name in ("README.md", "LICENSE"):
        _ = shutil.copyfile(_ROOT / name, stage / name)
    source = stage / "src/domain_kernel"
    entry = source / "bundles.py"
    manifest = (_ROOT / "pyproject.toml").read_text()
    version = 'version = "0.1.0"'
    if (
        manifest.count(version) != 1
        or manifest.count(_EXCLUSION) != 1
        or entry.read_text().count("PORTABLE_MODEL_CODEC = _BundleCodec()") != 1
        or "from domain_kernel.bundles import BundleValidation, DomainModelBundle, validate_bundle"
        not in (source / "__init__.py").read_text()
    ):
        raise RuntimeError("Review cutover wiring against the current SDK before qualifying it")
    _ = (stage / "pyproject.toml").write_text(
        manifest.replace(_EXCLUSION, "").replace(version, 'version = "0.1.0+wire2.check"')
    )
    _ = entry.write_text(_ENTRY)
    _ = subprocess.run(  # noqa: S603 - Fixed, local uv build of the temporary source copy.
        [uv, "build", "--wheel", "--no-sources"], cwd=stage, check=True
    )
    (wheel,) = (stage / "dist").glob("*.whl")
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    changes = "pyproject.toml and src/domain_kernel/bundles.py"
    _ = sys.stdout.write(f"Base {revision} with working sources. Staged {changes}.\n")
    _ = sys.stdout.write(f"{wheel.name} sha256:{digest}\n")
    return wheel


def _check(*, root: Path, wheel: Path, version: str) -> None:
    workspace = root / version
    workspace.mkdir()
    package = PackageInstaller(python=version).install(
        root=_ROOT, workspace=workspace, artifact=wheel, extras=()
    )
    package.check_modules(
        modules=("litellm", "docling", "psycopg", "rdflib", "boto3"), installed=False
    )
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
    _ = sys.stdout.write(f"Python {version} isolated wire 2.0 consumer passed.\n")


def main() -> None:
    """Check both supported interpreters or the requested interpreter in isolation."""
    with TemporaryDirectory(prefix="dk-wire2-") as path:
        root = Path(path)
        wheel = _build(root)
        for version in sys.argv[1:] or ("3.13", "3.14"):
            if version not in {"3.13", "3.14"}:
                raise ValueError("Select Python 3.13 or 3.14")
            _check(root=root, wheel=wheel, version=version)


if __name__ == "__main__":
    main()
