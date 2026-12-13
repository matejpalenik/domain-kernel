"""Definitions for name."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from domain_kernel.shared.domain.policies.lookup_naming_policy import LOOKUP_NAME_PATTERN

__all__ = ["_Name"]


type _Name = Annotated[str, Field(pattern=f"^{LOOKUP_NAME_PATTERN}$")]
