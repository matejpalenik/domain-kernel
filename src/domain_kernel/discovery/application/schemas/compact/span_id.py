"""Definitions for span id."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

__all__ = ["_SpanId"]


_SpanId = Annotated[str, Field(min_length=1, max_length=32)]
