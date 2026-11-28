"""Discovery state."""

from typing import TypedDict

from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult

__all__ = ["_State"]


class _State(TypedDict):
    batches: list[BatchResult]
