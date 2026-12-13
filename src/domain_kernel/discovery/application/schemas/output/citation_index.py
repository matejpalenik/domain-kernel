"""Definitions for citation index."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

__all__ = ["_CitationIndex"]


type _CitationIndex = Annotated[int, Field(gt=0)]
