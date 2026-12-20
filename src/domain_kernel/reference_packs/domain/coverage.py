"""Capture current reference choices and evaluate exact pack coverage."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.reference_packs.domain.contracts import (
    COVERAGE_VALIDATOR,
    MappingRelation,
    ObligationKind,
)
from domain_kernel.shared.diagnostics.issue import Issue

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.reference_packs.domain.packs import ReferencePack
    from domain_kernel.shared.domain.value_objects.reference_disposition import ReferenceDisposition


def missing_coverage(
    *, dispositions: Sequence[ReferenceDisposition], pack: ReferencePack | None
) -> tuple[Issue, ...]:
    """Report exact requirements with no reviewed equivalent or narrower meaning."""
    if pack is None:
        return ()
    covered = {
        choice.alignment.reference_id
        for choice in dispositions
        if choice.alignment is not None
        and choice.reference_pack == pack.pin
        and choice.alignment.relation in (MappingRelation.EQUIVALENT, MappingRelation.NARROWER)
    }
    return tuple(
        Issue(
            code="reference_coverage_missing",
            path=("reference_pack", "obligations", item.id.value),
            message="Review an equivalent or narrower local meaning for each required reference.",
        )
        for item in pack.obligations
        if item.required
        and (
            item.kind is not ObligationKind.COVERAGE
            or item.validator_id != COVERAGE_VALIDATOR
            or not set(item.reference_ids) <= covered
        )
    )
