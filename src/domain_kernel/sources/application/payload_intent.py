"""Stable identity for the supplied normalized and attributed capture formats."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.shared.json_value import JsonValue


def payload_intent(
    *,
    kind: str,
    names: tuple[str | None, str | None],
    digest: str,
    source_id: str | None,
) -> JsonValue:
    """Keep the caller's names for creation, or the exact source ID for a revision."""
    return kind, names, digest, source_id
