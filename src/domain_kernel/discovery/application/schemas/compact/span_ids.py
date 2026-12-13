"""Definitions for span ids."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from domain_kernel.discovery.application.schemas.compact.span_id import _SpanId

__all__ = ["_SpanIds"]


_SpanIds = Annotated[list[_SpanId], Field(max_length=6)]
