#!/usr/bin/env python3
"""Calculate issue quality and assignment holds from a completed Markdown scorecard."""

import sys
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Final

_RULES: Final = tuple(f"ISS-{number:03}" for number in range(1, 13))
_CONDITIONS: Final = ("Dependencies", "Environment", "Execution")
_CHALLENGES: Final = (
    "Alternative implementation",
    "Configuration changes",
    "Negative control",
    "Existing behavior",
    "Operational failure",
    "Authority",
)
_RECOMMENDATIONS: Final = frozenset({"ISS-009.D"})
_COLUMNS: Final = "ABCD"


class Scorecard:
    """Summarize reviewer decisions without inferring any from the issue text."""

    def __init__(self, *, markdown: str) -> None:
        """Validate all scorecard rows before calculating a result."""
        rows = self._read_rows(markdown=markdown)
        self._checks: Final = {
            f"{rule}.{column}": mark
            for rule in _RULES
            for column, mark in zip(_COLUMNS, rows[rule], strict=True)
        }
        self._conditions: Final = {name: rows[name] for name in _CONDITIONS}
        for challenge in _CHALLENGES:
            result = rows[challenge]
            if result == "Clear":
                continue
            if result in _RECOMMENDATIONS or self._checks.get(result) not in {"F", "U"}:
                msg = f"{challenge} needs Clear or a mandatory check marked F or U."
                raise ValueError(msg)

    def report(self) -> str:
        """Return the quality score, readiness and all holds."""
        counts = Counter(self._checks.values())
        applicable = len(self._checks) - counts["N"]
        score = (Decimal(10 * counts["P"]) / applicable).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        provisional = " provisional" if counts["U"] else ""
        gaps = [key for key, mark in self._checks.items() if mark in "FU"]
        required = [key for key in gaps if key not in _RECOMMENDATIONS]
        advisory = [key for key in gaps if key in _RECOMMENDATIONS]
        excluded = [key for key, mark in self._checks.items() if mark == "N"]
        holds = [name for name, mark in self._conditions.items() if mark != "P"]
        ready = (
            not required
            and self._conditions["Dependencies"] == self._conditions["Environment"] == "P"
        )
        eligible = ready and self._conditions["Execution"] == "P"
        lines = [
            f"- **Issue quality** {score}/10{provisional} ({counts['P']}/{applicable})",
            "- **Marks** " + ", ".join(f"{key} {counts[key]}" for key in "PFUN"),
            "- **Specification** " + ("HOLD" if required else "PASS"),
            "- **Readiness** " + ("READY" if ready else "HOLD"),
            "- **External conditions** "
            + ", ".join(f"{key} {mark}" for key, mark in self._conditions.items()),
            "- **Autonomous implementation** " + ("ELIGIBLE" if eligible else "HOLD"),
            "- **Holds** " + (", ".join([*required, *holds]) or "None"),
            "- **Recommendations to review** " + (", ".join(advisory) or "None"),
            "- **Excluded** " + (", ".join(excluded) or "None"),
        ]
        return "\n".join(lines) + "\n"

    @classmethod
    def _read_rows(cls, *, markdown: str) -> dict[str, str]:
        if not markdown.startswith("# Issue readiness review · v1.2\n"):
            msg = "Use the v1.2 scorecard and complete the ambiguity challenge."
            raise ValueError(msg)
        rows: dict[str, str] = {}
        for line in markdown.splitlines():
            if not line.strip().startswith("|"):
                continue
            key, marks, evidence = (
                cell.strip()
                for cell in line.strip().removeprefix("|").removesuffix("|").split("|", 2)
            )
            if key in {"Check", "Challenge", "---"}:
                continue
            if key in rows or not evidence:
                msg = f"{key} needs one row with evidence."
                raise ValueError(msg)
            if key not in _CHALLENGES:
                cls._validate_marks(key=key, marks=marks)
            rows[key] = marks
        missing = [key for key in (*_RULES, *_CONDITIONS, *_CHALLENGES) if key not in rows]
        if missing:
            msg = "Missing rows: " + ", ".join(missing)
            raise ValueError(msg)
        return rows

    @staticmethod
    def _validate_marks(*, key: str, marks: str) -> None:
        if key in _CONDITIONS and marks in {"P", "F", "U"}:
            return
        if key in {"ISS-006", "ISS-007"} and marks == "NNNN":
            return
        if key in _RULES and len(marks) == len(_COLUMNS):
            for column, mark in zip(_COLUMNS, marks, strict=True):
                if mark not in "PFU" and not (
                    mark == "N" and f"{key}.{column}" in _RECOMMENDATIONS
                ):
                    break
            else:
                return
        msg = f"Invalid row or marks for {key}: {marks!r}."
        raise ValueError(msg)


if __name__ == "__main__":
    if len(sys.argv[1:]) != 1:
        sys.exit("Usage: score_issue.py REVIEW.md")
    try:
        card = Scorecard(markdown=Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"Invalid scorecard: {error}")
    _ = sys.stdout.write(card.report())
