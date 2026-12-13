"""Definitions for text."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

__all__ = ["_Text"]


type _Text = Annotated[str, Field(min_length=1)]
