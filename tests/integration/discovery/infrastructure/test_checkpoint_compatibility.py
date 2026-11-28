"""Replay a synthetic graph checkpoint written before discovery was reorganized."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from domain_kernel import LangGraphDiscoveryGateway, ModelResponse
from tests.support.discovery.make_request import make_request

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


class _CompletedGraphFixture(BaseModel):
    """Pin the exact stage pointer, bytes, and final provider result."""

    checkpoint_key: str
    checkpoint_digest: str
    checkpoint_json: str
    expected: ModelResponse


async def test_replay_original_graph_checkpoint_without_a_provider(tmp_path: Path) -> None:
    pytest.importorskip("langgraph.graph")
    fixture_path = Path(__file__).parent / "fixtures" / "completed_graph_checkpoint.json"
    fixture = _CompletedGraphFixture.model_validate_json(fixture_path.read_bytes())
    objects = tmp_path / "checkpoints" / "objects"
    objects.mkdir(parents=True)
    _ = (objects / fixture.checkpoint_digest).write_text(fixture.checkpoint_json)
    _ = (objects.parent / fixture.checkpoint_key).write_text(fixture.checkpoint_digest)

    gateway = LangGraphDiscoveryGateway(
        evidence_bound=False,
        verification="aggregate",
        profile="discovery-standards-v1",
        directory=tmp_path,
        gateway=None,
    )
    request = make_request(
        name="lookup",
        text="This code locates a provision.",
        scope="Understand lookup codes.",
        arm="pre-refactor",
    )
    result = await gateway.generate(request=request)

    assert result == fixture.expected
    assert not (tmp_path / "stages.sqlite3").exists()
