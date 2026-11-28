"""Pin schemas that contribute bytes to discovery request and replay identities."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from domain_kernel.discovery.application.codecs.structured_output import StructuredOutput
from domain_kernel.discovery.application.schemas.aggregate.verdicts import (
    Verdicts as AggregateVerdicts,
)
from domain_kernel.discovery.application.schemas.claims.verdicts import Verdicts
from domain_kernel.discovery.application.schemas.compact.span_draft import _SpanDraft
from domain_kernel.discovery.application.schemas.compact.span_repair import _SpanRepair

if TYPE_CHECKING:
    from pydantic import BaseModel


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        (AggregateVerdicts, "aac12873f35e571745e7cf6321e610ec6623ebf001a186a15a74a9a1aa4191b1"),
        (Verdicts, "d53a6b29400a1ca22d9dcb253e6a805e2317b41ea0b9732f227fe7111080bf1c"),
        (_SpanDraft, "fd847a7ab3153bb15264c989c4afa25cda496b0d00215bdc4c97b3850afa7d92"),
        (_SpanRepair, "aac2aec3888727ee422be0cbfd647ce26a9460bd4f0af91d193d2745c03f151d"),
    ],
)
def test_provider_models_keep_their_wire_schemas(model: type[BaseModel], expected: str) -> None:
    schema = json.dumps(model.model_json_schema(), ensure_ascii=False)
    assert sha256(schema.encode()).hexdigest() == expected


def test_standalone_proposal_schema_keeps_its_request_identity() -> None:
    schema = StructuredOutput.response_schema()

    assert sha256(schema.encode()).hexdigest() == (
        "68e3cda6bd5beb82b5ed8f4049b58b380ded03bf1ab63364fceacd80c25b70a9"
    )
