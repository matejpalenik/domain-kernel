"""Execute the packaged mortgage tutorial in fresh offline kernels."""

from __future__ import annotations

import argparse

from examples.notebooks._preview.validation import FOLDER, Coverage, execute


class _Options(argparse.Namespace):
    """The optional restart check for an unpacked or checked-out tour."""

    verify_resume: bool = False


def main() -> None:
    """Exercise the same tutorial readers run from the distributed notebook."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--verify-resume", action="store_true")
    options = parser.parse_args(namespace=_Options())
    coverage = Coverage.model_validate_json((FOLDER / "coverage.json").read_bytes())
    execute(coverage=coverage, verify_resume=options.verify_resume)


if __name__ == "__main__":
    main()
