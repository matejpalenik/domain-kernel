"""Observe named scenarios in a single isolated installed Python process."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from types import FrameType


class ScenarioProbe:
    """Require each declared top-level function to run in the copied application."""

    def __init__(self, *, script: Path, scenarios: tuple[str, ...]) -> None:
        """Bind the required top-level functions to their exact source file."""
        self._script: Final = script
        self._missing: Final = set(scenarios)

    def run(self) -> None:
        """Run the original entry point and propagate every application failure."""
        # A reachable call in the syntax tree may sit behind a branch that never runs.
        sys.setprofile(self._observe)
        try:
            _ = runpy.run_path(str(self._script), run_name="__main__")
        except SystemExit as error:
            if error.code not in (None, 0):
                raise
        finally:
            sys.setprofile(None)
        if self._missing:
            name = f"{self._script.stem}.{min(self._missing)}"
            message = f"Unexecuted installed consumer {name}"
            raise RuntimeError(message)

    def _observe(self, frame: FrameType, event: str, _argument: object) -> None:
        if event == "call" and frame.f_code.co_filename == str(self._script):
            self._missing.discard(frame.f_code.co_qualname)
            if not self._missing:
                sys.setprofile(None)


if __name__ == "__main__":
    _, path, expected, *arguments = sys.argv
    sys.argv = [path, *arguments]
    ScenarioProbe(script=Path(path), scenarios=tuple(expected.split(","))).run()
