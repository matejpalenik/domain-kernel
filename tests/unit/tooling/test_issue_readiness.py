"""Check the issue rubric calculator against the scorecard distributed with the skill."""

import runpy
import sys
from pathlib import Path

import pytest

_SKILL = Path(__file__).resolve().parents[3] / ".agents/skills/github-issue-engineering-standards"
_SCRIPT = _SKILL / "scripts/score_issue.py"


@pytest.mark.parametrize("asset", ["assets/issue-template.md", "references/worked-example.md"])
def test_opening_starts_with_business_context(asset: str) -> None:
    body = (_SKILL / asset).read_text(encoding="utf-8")
    if body.startswith("# "):
        body = body.partition("\n")[2].lstrip()
    opening = body.split("\n## ", maxsplit=1)[0]
    assert opening.startswith("## Business context and expected behavior\n")
    assert "logistics company" in opening.lower()


@pytest.fixture
def scorecard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    template = (_SKILL / "assets/issue-scorecard.md").read_text(encoding="utf-8")
    challenges, evidence = template.split("## Evidence\n")
    filled = (
        challenges.replace("| ? | |", "| Clear | Observation |")
        + "## Evidence\n"
        + evidence.replace("| ???? | |", "| PPPP | Evidence |").replace("| ? | |", "| P | Grant |")
    )
    path = tmp_path / "review.md"
    _ = path.write_text(filled, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(_SCRIPT), str(path)])
    return path


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, ("10.0/10", "ELIGIBLE", "48/48")),
        ({"ISS-001": "FPPP"}, ("9.8/10", "HOLD", "ISS-001.A")),
        ({"ISS-001": "PPPF"}, ("9.8/10", "HOLD", "**Holds** ISS-001.D")),
        ({"ISS-001": "PPPU"}, ("9.8/10 provisional", "HOLD", "**Holds** ISS-001.D")),
        ({"ISS-009": "PPPF"}, ("9.8/10", "ELIGIBLE", "ISS-009.D")),
        ({"ISS-009": "PPPU"}, ("9.8/10", "ELIGIBLE", "provisional")),
        ({"ISS-002": "UPPP"}, ("9.8/10", "HOLD", "provisional")),
        ({"ISS-006": "NNNN", "ISS-007": "NNNN"}, ("10.0/10", "ELIGIBLE", "40/40")),
        ({"ISS-009": "PPPN"}, ("10.0/10", "ELIGIBLE", "47/47")),
        ({"ISS-005": "PFFF"}, ("9.4/10", "HOLD", "ISS-005.D")),
        ({"Dependencies": "F"}, ("10.0/10", "HOLD", "**Readiness** HOLD")),
        ({"Environment": "U"}, ("10.0/10", "HOLD", "**Readiness** HOLD")),
        ({"Execution": "F"}, ("10.0/10", "HOLD", "**Readiness** READY")),
    ],
)
def test_ratings_separate_score_from_eligibility(
    scorecard: Path,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, str],
    expected: tuple[str, str, str],
) -> None:
    card = scorecard.read_text(encoding="utf-8")
    for row, marks in changes.items():
        card = card.replace(f"| {row} | {'P' * len(marks)} |", f"| {row} | {marks} |")
    _ = scorecard.write_text(card, encoding="utf-8")

    _ = runpy.run_path(str(_SCRIPT), run_name="__main__")

    report = capsys.readouterr().out
    rating, decision, detail = expected
    assert f"**Issue quality** {rating}" in report
    assert f"**Autonomous implementation** {decision}" in report
    assert detail in report


def test_example_review_reproduces_its_decision(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    example = _SKILL / "references/example-review.md"
    expected = example.read_text(encoding="utf-8").split("## Decision\n\n")[1]
    monkeypatch.setattr(sys, "argv", [str(_SCRIPT), str(example)])

    _ = runpy.run_path(str(_SCRIPT), run_name="__main__")

    assert capsys.readouterr().out == expected


@pytest.mark.parametrize("mark", ["F", "U"])
def test_open_challenge_references_a_hold_without_double_counting(
    scorecard: Path, capsys: pytest.CaptureFixture[str], mark: str
) -> None:
    card = scorecard.read_text(encoding="utf-8").replace("ISS-008 | PPPP", f"ISS-008 | PP{mark}P")
    card = card.replace("Negative control | Clear", "Negative control | ISS-008.C")
    card = card.replace("Existing behavior | Clear", "Existing behavior | ISS-008.C")
    _ = scorecard.write_text(card, encoding="utf-8")
    _ = runpy.run_path(str(_SCRIPT), run_name="__main__")

    report = capsys.readouterr().out
    assert "(47/48)" in report
    assert "**Holds** ISS-008.C\n" in report
    assert "**Autonomous implementation** HOLD" in report


def test_no_passes_gives_zero(scorecard: Path, capsys: pytest.CaptureFixture[str]) -> None:
    card = scorecard.read_text(encoding="utf-8").replace("PPPP", "FFFF")
    _ = scorecard.write_text(card, encoding="utf-8")

    _ = runpy.run_path(str(_SCRIPT), run_name="__main__")

    assert "**Issue quality** 0.0/10 (0/48)" in capsys.readouterr().out


def test_reports_every_hold_and_rounds_exact_halves_up(
    scorecard: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    card = scorecard.read_text(encoding="utf-8")
    card = card.replace("ISS-006 | PPPP", "ISS-006 | NNNN").replace(
        "ISS-007 | PPPP", "ISS-007 | NNNN"
    )
    card = card.replace("ISS-008 | PPPP", "ISS-008 | PFPU").replace(
        "ISS-011 | PPPP", "ISS-011 | FPPP"
    )
    card = card.replace("Execution | P", "Execution | F")
    _ = scorecard.write_text(card, encoding="utf-8")

    _ = runpy.run_path(str(_SCRIPT), run_name="__main__")

    report = capsys.readouterr().out
    assert "37/40" in report
    assert "9.3/10" in report
    for cause in ("ISS-008.B", "ISS-008.D", "ISS-011.A", "Execution", "HOLD"):
        assert cause in report


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("v1.2", "v1.0"),
        ("v1.2", "v1.1"),
        ("v1.2", "v2.0"),
        ("| Authority | Clear | Observation |", ""),
        ("Authority | Clear", "Authority | ?"),
        ("Authority | Clear | Observation", "Authority | Clear | "),
        ("Negative control | Clear", "Negative control | ISS-009.C"),
        ("Operational failure | Clear", "Operational failure | Environment"),
        ("Configuration changes | Clear", "Configuration changes | ISS-100.A"),
        ("Existing behavior | Clear", "Authority | Clear"),
        ("| Authority | Clear | Observation |", "| Authority |"),
        ("ISS-012", "ISS-011"),
        ("| ISS-004 | PPPP | Evidence |", ""),
        ("ISS-006 | PPPP", "ISS-006 | PPNP"),
        ("ISS-001 | PPPP", "ISS-001 | NNNN"),
        ("ISS-001 | PPPP", "ISS-001 | PPPN"),
        ("ISS-009 | PPPP", "ISS-009 | PPP?"),
        ("ISS-005 | PPPP", "ISS-005 | PPP"),
        ("ISS-001 | PPPP | Evidence", "ISS-001 | PPPP | "),
        ("Execution | P", "Execution | N"),
    ],
)
def test_invalid_reviews_never_produce_a_score(
    scorecard: Path, capsys: pytest.CaptureFixture[str], before: str, after: str
) -> None:
    card = scorecard.read_text(encoding="utf-8").replace(before, after)
    _ = scorecard.write_text(card, encoding="utf-8")

    with pytest.raises(SystemExit) as error:
        _ = runpy.run_path(str(_SCRIPT), run_name="__main__")

    assert error.value.code != 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    ("rule", "marks", "check"),
    [
        ("ISS-009", "PPPF", "ISS-009.D"),
        ("ISS-006", "NNNN", "ISS-006.A"),
    ],
)
def test_challenge_cannot_link_to_an_advisory_or_exclusion(
    scorecard: Path, rule: str, marks: str, check: str
) -> None:
    card = scorecard.read_text(encoding="utf-8").replace(f"{rule} | PPPP", f"{rule} | {marks}")
    card = card.replace("Authority | Clear", f"Authority | {check}")
    _ = scorecard.write_text(card, encoding="utf-8")

    with pytest.raises(SystemExit, match="Authority"):
        _ = runpy.run_path(str(_SCRIPT), run_name="__main__")
