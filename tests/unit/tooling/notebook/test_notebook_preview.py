from __future__ import annotations

import pytest

from examples.notebooks._preview.validation import (
    FOLDER,
    Coverage,
    Notebook,
    check_coverage,
    restart_signature,
)


@pytest.fixture
def notebook() -> Notebook:
    return Notebook.model_validate_json((FOLDER / "domain-kernel-tour.ipynb").read_bytes())


@pytest.fixture
def coverage() -> Coverage:
    return Coverage.model_validate_json((FOLDER / "coverage.json").read_bytes())


def test_kernel_restart_signature_preserves_bytes_across_stream_frames() -> None:
    combined = [{"output_type": "stream", "name": "stdout", "text": "model sha256:bundle\n"}]
    split = [
        {"output_type": "stream", "name": "stdout", "text": "model "},
        {"output_type": "stream", "name": "stderr", "text": "Kernel diagnostic"},
        {"output_type": "stream", "name": "stdout", "text": ["sha256:", "bundle\n"]},
    ]
    assert restart_signature(outputs=combined) == restart_signature(outputs=split)
    split[-1]["text"] = "sha256:changed\n"
    assert restart_signature(outputs=combined) != restart_signature(outputs=split)


def test_saved_notebook_labels_replay_and_shows_mortgage_comparison(notebook: Notebook) -> None:
    assert "Discovery uses labelled scripted" in notebook.cells[0].text
    result = next(cell for cell in notebook.cells if cell.id == "mortgage-compare")
    output = restart_signature(outputs=result.outputs)
    assert "Closing Costs · $8,054.00 → $9,712.10" in output
    assert "Cash to Close · $16,054.00 → $14,147.26" in output
    assert "Seller Credits · - $2,500.00" in output
    assert "Loan Estimate PDF page 2 and Closing Disclosure PDF page 2" in output


def test_coverage_rejects_missing_cells_and_changed_fixture_pins(
    notebook: Notebook, coverage: Coverage
) -> None:
    incomplete = notebook.model_copy(
        update={"cells": [cell for cell in notebook.cells if cell.id != "mortgage-export"]}
    )
    with pytest.raises(ValueError, match="Missing executable SDK cell"):
        check_coverage(notebook=incomplete, coverage=coverage)
    changed = coverage.model_copy(update={"fixture_hashes": {"fixtures/sources.json": "invalid"}})
    with pytest.raises(ValueError, match="Fixture pin changed"):
        check_coverage(notebook=notebook, coverage=changed)


def test_coverage_rejects_a_missing_owner_or_test(notebook: Notebook, coverage: Coverage) -> None:
    coverage.supporting[-1].owners = ["DK-044"]
    with pytest.raises(ValueError, match="43 v1 capability IDs"):
        check_coverage(notebook=notebook, coverage=coverage)
    coverage.supporting[-1].owners = ["DK-041", "DK-042", "DK-043"]
    coverage.steps[0].automated_checks = ["tests/missing.py"]
    with pytest.raises(ValueError, match="Missing or invalid acceptance evidence"):
        check_coverage(notebook=notebook, coverage=coverage)


@pytest.mark.parametrize(
    ("update", "error"),
    [
        ({"source": "# Future SDK operation"}, "Missing executable SDK cell"),
        ({"source": "pass\n..."}, "Missing executable SDK cell"),
        ({"outputs": []}, "Missing expected SDK output"),
    ],
)
def test_sdk_coverage_requires_executable_cells_and_observed_output(
    notebook: Notebook, coverage: Coverage, update: dict[str, object], error: str
) -> None:
    notebook.cells = [
        cell.model_copy(update=update) if cell.id == "mortgage-export" else cell
        for cell in notebook.cells
    ]
    with pytest.raises(ValueError, match=error):
        check_coverage(notebook=notebook, coverage=coverage)
