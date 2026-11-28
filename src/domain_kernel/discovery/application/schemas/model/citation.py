"""Definitions for citation."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

__all__ = ["_Citation"]


type _Citation = Annotated[int, Field(gt=0)]
