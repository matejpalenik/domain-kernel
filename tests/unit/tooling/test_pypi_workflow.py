"""Exercise the real PyPI preflight steps with local files and a simulated GitHub run."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest
import yaml
from pydantic import BaseModel

from tests.support.repository_root import REPOSITORY_ROOT

if TYPE_CHECKING:
    from pathlib import Path

_SHA = "1" * 40
_REPO = "prague-engineering/domain-kernel"
_WORKFLOW = REPOSITORY_ROOT / ".github/workflows/publish-pypi.yml"
_GH = """
gh() {
  case "$2" in
    "repos/$GITHUB_REPOSITORY/branches/main") echo "$CURRENT_SHA" ;;
    "repos/$GITHUB_REPOSITORY/actions/runs/42") echo "$CI_RESPONSE" ;;
    *) return 1 ;;
  esac
}
"""


class _Step(BaseModel):
    run: str = ""
    uses: str = ""


class _Job(BaseModel):
    permissions: dict[str, str]
    steps: list[_Step]
    environment: str = ""


class _Workflow(BaseModel):
    env: dict[str, str]
    jobs: dict[str, _Job]


@pytest.fixture(scope="module")
def workflow() -> _Workflow:
    return _Workflow.model_validate(yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8")))


def test_only_the_protected_job_can_publish(workflow: _Workflow) -> None:
    verify = workflow.jobs["verify"]
    publish = workflow.jobs["publish"]
    assert "id-token" not in verify.permissions
    assert publish.environment == "pypi"
    assert publish.permissions["id-token"] == "write"
    assert all("checkout" not in step.uses for step in publish.steps)
    assert all("uv publish" not in step.run for step in verify.steps)
    assert publish.steps[1:-1] == verify.steps
    assert "--trusted-publishing always" in publish.steps[-1].run


@pytest.mark.parametrize(
    ("change", "accepted"),
    [
        ({}, True),
        ({"PUBLISH": "false", "APPROVED_SHA": "", "WHEEL_HASH": "", "SDIST_HASH": ""}, True),
        ({"CURRENT_SHA": "stale"}, False),
        ({"APPROVED_SHA": "stale"}, False),
        ({"GITHUB_RUN_ATTEMPT": "2"}, False),
        ({"CI_RUN_ID": "../42"}, False),
        ({"WHEEL_HASH": ""}, False),
        ({"SDIST_HASH": "0" * 64}, False),
        ({"event": "pull_request"}, False),
        ({"path": ".github/workflows/other.yml"}, False),
        ({"head_sha": "different"}, False),
        ({"head_branch": "work"}, False),
        ({"conclusion": "failure"}, False),
        ({"status": "in_progress"}, False),
    ],
)
def test_candidate_checks(
    workflow: _Workflow, tmp_path: Path, change: dict[str, str], *, accepted: bool
) -> None:
    bash = shutil.which("bash")
    if not bash or not shutil.which("jq") or not shutil.which("sha256sum"):
        pytest.skip("The GitHub runner uses bash, jq and sha256sum")
    ci = {
        "event": "push",
        "path": ".github/workflows/ci.yml",
        "head_sha": _SHA,
        "head_branch": "main",
        "status": "completed",
        "conclusion": "success",
    }
    env = {
        "GITHUB_SHA": _SHA,
        "GITHUB_REPOSITORY": _REPO,
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        "CURRENT_SHA": _SHA,
        "APPROVED_SHA": _SHA,
        "PUBLISH": "true",
        "CI_RUN_ID": "42",
    }
    for key in ("WHEEL", "SDIST"):
        name = workflow.env[key]
        _ = (tmp_path / name).write_bytes(key.encode())
        env[key] = name
        env[f"{key}_HASH"] = hashlib.sha256(key.encode()).hexdigest()
    for key, value in change.items():
        (ci if key in ci else env)[key] = value
    env["CI_RESPONSE"] = json.dumps({**ci, "repository": {"full_name": _REPO}})
    source, download, files = workflow.jobs["verify"].steps
    assert download.uses.startswith("actions/download-artifact@")
    result = subprocess.run(  # noqa: S603 -- only the two reviewed, read-only steps with a local gh fixture
        [bash, "-c", _GH + source.run + "\n" + files.run],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert (result.returncode == 0) is accepted, result.stderr
