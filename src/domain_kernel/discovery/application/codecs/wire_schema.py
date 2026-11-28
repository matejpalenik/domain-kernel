"""Definitions for wire schema."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic.config import JsonDict


class WireSchema:
    """Keep descriptive Python documentation out of the provider wire schema."""

    @staticmethod
    def strip_description(schema: JsonDict) -> None:
        # Editorial docstring changes must not invalidate provider receipts.
        """Remove Python documentation from the provider schema without changing its fields."""
        _ = schema.pop("description", None)
