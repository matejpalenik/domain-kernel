"""Discovery context."""

from __future__ import annotations

from pydantic import BaseModel

from domain_kernel.discovery.infrastructure.langgraph.approved import _Approved

__all__ = ["_Context"]


class _Context(BaseModel):
    approved_meanings: tuple[_Approved, ...] = ()
