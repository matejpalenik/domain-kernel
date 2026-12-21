"""Capture current reference choices and evaluate exact pack coverage."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.portable.records import DecisionSummary
from domain_kernel.reference_packs.domain.coverage import missing_coverage
from domain_kernel.shared.diagnostics.issue import Issue

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.models import ReferencePackPin
    from domain_kernel.modeling.domain.snapshots import Candidate
    from domain_kernel.reference_packs.domain.packs import ReferencePack
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.review.domain.models import DecisionRecord
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.reference_disposition import ReferenceDisposition


def _active(
    *,
    definitions: Sequence[Definition],
    decisions: Sequence[DecisionRecord],
    pack: ReferencePackPin,
) -> tuple[ReferenceDisposition, ...]:
    revisions = {item.id: item.revision for item in definitions}
    reviewed: list[ReferenceDisposition] = []
    superseded: set[DecisionId] = set()
    for record in decisions:
        if record.member_decision_ids:
            continue
        for change in record.applied_changes.reference_disposition_changes:
            if change.before is not None and change.before.decision_id is not None:
                superseded.add(change.before.decision_id)
            after = change.after
            if (
                after is not None
                and after.reference_pack == pack
                and after.definition_revision == revisions.get(after.definition_id)
            ):
                reviewed.append(after)
    return tuple(
        sorted(
            (item for item in reviewed if item.decision_id not in superseded),
            key=lambda item: item.definition_id.value,
        )
    )


def active_dispositions(
    *,
    definitions: Sequence[Definition],
    decisions: Sequence[DecisionRecord],
    pack: ReferencePackPin | None,
) -> tuple[ReferenceDisposition, ...]:
    """Reconstruct the deterministic current reference choices from attributed decisions."""
    if pack is None:
        return ()
    return _active(definitions=definitions, decisions=decisions, pack=pack)


def coverage_blockers(*, candidate: Candidate, pack: ReferencePack | None) -> tuple[Issue, ...]:
    """Require appropriate reviewed mappings for any required coverage obligations."""
    return missing_coverage(dispositions=candidate.content.reference_dispositions, pack=pack)


def reference_context_issues(
    *,
    candidate: Candidate,
    pack: ReferencePack | None,
) -> tuple[Issue, ...]:
    """Require the exact materialized selection and current attributed references."""
    actual_pin = None if pack is None else pack.pin
    expected = candidate.content.reference_dispositions
    active = {item.id: item.revision for item in candidate.content.definitions}
    decisions = {
        row.id: (row.definition_id, row.revision, row.action, row.reason)
        for row in candidate.decision_summaries
        if isinstance(row, DecisionSummary) and row.action in ("mapped", "local_extension")
    }
    if candidate.reference_pack != actual_pin or any(
        item.reference_pack != actual_pin
        or item.definition_id not in active
        or item.definition_revision != active[item.definition_id]
        or item.decision_id is None
        or decisions.get(item.decision_id)
        != (item.definition_id, item.definition_revision, item.disposition.value, item.rationale)
        for item in expected
    ):
        return (
            Issue(
                code="reference_context_unavailable",
                path=("reference_pack",),
                message="Materialize the exact pack and current reviewed reference dispositions.",
            ),
        )
    if pack is None:
        return ()
    known = {
        item.id
        for item in (*pack.definitions, *(item for p in pack.patterns for item in p.definitions))
    }
    if any(
        item.alignment is not None and item.alignment.reference_id not in known for item in expected
    ):
        return (
            Issue(
                code="reference_target_unavailable",
                path=("reference_pack",),
                message="Use the exact reference definitions in the selected pack.",
            ),
        )
    return tuple(pack.validate().issues)
