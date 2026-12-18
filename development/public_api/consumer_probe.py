"""Observe named scenarios in a single isolated installed Python process."""

from __future__ import annotations

import runpy
import sys
from inspect import getattr_static
from pathlib import Path
from types import CodeType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from types import FrameType


class ScenarioProbe:
    """Require each scenario to call its own installed SDK operations directly."""

    def __init__(self, *, script: Path, requirements: tuple[str, ...]) -> None:
        """Bind each consumer to its required operations, including shared scenarios."""
        self._script: Final = script
        self._requirements: Final = requirements
        self._calls: Final[dict[str, list[tuple[CodeType, type[object] | None]]]] = {}

    def run(self) -> None:
        """Run the original entry point and propagate every application failure."""
        # A reachable call in the syntax tree may sit behind a branch that never runs.
        sys.setprofile(self._observe)
        try:
            supplied: dict[str, object] = {}
            if self._script.stem == "pipeline":
                fixture: dict[str, object] = runpy.run_path(
                    str(Path(__file__).with_name("evidence_fixture.py"))
                )
                supplied["open_fixture"] = fixture["open_fixture"]
                supplied["open_strategy"] = fixture["open_strategy"]
            _ = runpy.run_path(str(self._script), run_name="__main__", init_globals=supplied)
        except SystemExit as error:
            if error.code not in (None, 0):
                raise
        finally:
            sys.setprofile(None)
        for requirement in self._requirements:
            name, _, operation = requirement.partition(":")
            if name not in self._calls:
                message = f"Unexecuted installed consumer {name}"
                raise RuntimeError(message)
            expected, owner = self._operation(operation)
            if not any(
                code is expected and (owner is None or receiver is owner)
                for code, receiver in self._calls[name]
            ):
                message = f"{name} did not call {operation}"
                raise RuntimeError(message)

    @staticmethod
    def _operation(operation: str) -> tuple[CodeType | None, type[object] | None]:
        # Resolve only after execution so observing a consumer cannot trigger lazy imports.
        owner, _, member = operation.partition(".")
        target: object = getattr(sys.modules.get("domain_kernel"), owner, None)
        receiver: type[object] | None = None
        if isinstance(target, type):
            member = member or "__init__"
            if not isinstance(getattr_static(target, member, None), staticmethod):
                receiver = target
            target = getattr(target, member, None)
        code: object = getattr(target, "__code__", None)
        return (code if isinstance(code, CodeType) else None), receiver

    @staticmethod
    def _receiver(frame: FrameType) -> type[object] | None:
        # A shared initializer or inherited method has the same code for several SDK types.
        # Keep only the receiver type, never the frame or its application data.
        if not frame.f_code.co_argcount:
            return None
        first: object = frame.f_locals.get(frame.f_code.co_varnames[0])
        return first if isinstance(first, type) else type(first)

    def _observe(self, frame: FrameType, event: str, _argument: object) -> None:
        if event != "call":
            return
        if frame.f_code.co_filename == str(self._script):
            name = f"{self._script.stem}.{frame.f_code.co_qualname}"
            _ = self._calls.setdefault(name, [])
        caller = frame.f_back
        if caller is not None and caller.f_code.co_filename == str(self._script):
            name = f"{self._script.stem}.{caller.f_code.co_qualname}"
            if name in self._calls:
                self._calls[name].append((frame.f_code, self._receiver(frame)))


if __name__ == "__main__":
    _, path, expected, *arguments = sys.argv
    sys.argv = [path, *arguments]
    ScenarioProbe(script=Path(path), requirements=tuple(expected.split(","))).run()
