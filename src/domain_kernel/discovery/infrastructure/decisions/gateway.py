"""Discovery gateway."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from time import monotonic
from typing import TYPE_CHECKING, final, override
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway
from domain_kernel.discovery.application.schemas.decisions.reply import Reply
from domain_kernel.discovery.infrastructure.decisions.mappers.decisions_response_mapper import (
    DecisionsResponseMapper,
)
from domain_kernel.discovery.infrastructure.decisions.provider_reply import _ProviderReply
from domain_kernel.discovery.infrastructure.decisions.usage import _Usage
from domain_kernel.discovery.infrastructure.openai_decisions import (
    OpenAIDecisions,
)
from domain_kernel.shared.json_value import JsonValue

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.application.results.model_response import ModelResponse


_LOGGER = logging.getLogger("domain_kernel.discovery.infrastructure.openai_decisions")
_BODY = TypeAdapter(dict[str, JsonValue])
_OBJECT = TypeAdapter(dict[str, object])


@final
@dataclass(frozen=True, kw_only=True)
class Gateway(ModelGateway):
    """Adapt the private gate packet to a detached replay receipt."""

    api_key: str = field(repr=False)

    @override
    async def generate(self, *, request: ModelRequest) -> ModelResponse:
        """Send the captured endpoint decision request and return sanitized provider metadata."""
        payload = _BODY.validate_json(request.context_json or "{}")
        started = monotonic()
        request_id = uuid4().hex
        upstream = None
        usage = _Usage()
        _LOGGER.info("Dispatching Decisions request %s", request_id)

        try:
            async with asyncio.timeout(request.timeout_seconds):
                raw, upstream = await OpenAIDecisions.post(
                    body=payload,
                    api_key=self.api_key,
                    timeout_seconds=request.timeout_seconds,
                    client_request_id=request_id,
                )

            item = _OBJECT.validate_python(raw)
            usage = OpenAIDecisions.usage(item.get("usage"))
            answers = _ProviderReply.model_validate(item).answers
            reply = Reply(status="ok", seconds=monotonic() - started, answers=answers)
        except TimeoutError:
            reply = Reply(status="timeout", seconds=monotonic() - started)
        except (ValidationError, ValueError, TypeError):
            reply = Reply(status="malformed", seconds=monotonic() - started)
        except Exception:  # noqa: BLE001 - Preserve the sanitized unavailable receipt.
            reply = Reply(status="unavailable", seconds=monotonic() - started)

        return DecisionsResponseMapper.to_response(
            reply=reply, usage=usage, request_id=upstream or request_id
        )
