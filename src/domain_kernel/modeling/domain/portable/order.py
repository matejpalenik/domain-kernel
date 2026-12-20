"""Canonicalize set-valued inventories, preserving semantic order and duplicates for checks."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from domain_kernel.shared.domain.value_objects.attribution_selector import digest, normalized_body

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.portable.records import (
        ContributingScope,
        DecisionSummary,
        RetainedContent,
        RetainedRevision,
        ReviewedSupport,
    )
    from domain_kernel.shared.domain.value_objects.definition_support import AttributionException


def _assertion[T: (ReviewedSupport, AttributionException)](claim: T) -> T:
    groups = tuple(
        replace(group, witnesses=tuple(sorted(group.witnesses, key=lambda w: w.id.value)))
        for group in claim.evidence
    )
    return replace(
        claim,
        qualifications=tuple(sorted(claim.qualifications, key=lambda q: digest(q).value)),
        evidence=tuple(sorted(groups, key=lambda g: digest(g).value)),
    )


def _revision(item: RetainedRevision) -> RetainedRevision:
    support = _assertion(item.support)
    children = tuple(
        _assertion(child)
        for child in sorted(support.exceptions, key=lambda c: digest(c.selector).value)
    )
    return replace(
        item,
        body=normalized_body(item.body),
        support=replace(support, exceptions=children),
        replacement_ids=tuple(sorted(item.replacement_ids, key=lambda i: i.value)),
        evidence=tuple(sorted(item.evidence, key=lambda e: e.id.value)),
    )


def ordered_content(content: RetainedContent) -> RetainedContent:
    """Preserve body sequences, decision order and field semantics fixed by #79."""
    return replace(
        content,
        definitions=tuple(
            _revision(d) for d in sorted(content.definitions, key=lambda d: d.id.value)
        ),
        retired_definitions=tuple(
            _revision(d) for d in sorted(content.retired_definitions, key=lambda d: d.id.value)
        ),
        source_alignments=tuple(
            replace(a, evidence=tuple(sorted(a.evidence, key=lambda e: e.id.value)))
            for a in sorted(content.source_alignments, key=lambda a: a.proposal_id.value)
        ),
        reference_dispositions=tuple(
            sorted(content.reference_dispositions, key=lambda d: d.definition_id.value)
        ),
    )


def ordered_summary(row: DecisionSummary) -> DecisionSummary:
    """Sort inspected run references without changing confirmation receipts."""
    return replace(
        row,
        attempts=tuple(
            replace(
                attempt,
                required_proposals=tuple(sorted(attempt.required_proposals, key=lambda p: p.value)),
                gap_ids=tuple(sorted(attempt.gap_ids, key=lambda g: g.value)),
            )
            for attempt in sorted(
                row.attempts, key=lambda a: (a.run_id.value, a.version, a.proposal_id.value)
            )
        ),
    )


def ordered_scope(scope: ContributingScope) -> ContributingScope:
    """Order terminal observations by version and each set by nominal identity."""
    return replace(
        scope,
        attempts=tuple(
            replace(
                attempt,
                sources=tuple(sorted(attempt.sources, key=lambda s: (s[0].value, s[1].value))),
                # Failure indices are part of the recorded observation codes.
            )
            for attempt in sorted(scope.attempts, key=lambda a: a.version)
        ),
        retained=tuple(sorted(scope.retained, key=lambda r: (r[0].value, r[1]))),
        proposals=tuple(sorted(scope.proposals, key=lambda p: p.value)),
        gaps=tuple(
            replace(gap, prior_witnesses=tuple(sorted(gap.prior_witnesses, key=lambda w: w.value)))
            for gap in sorted(scope.gaps, key=lambda g: g.id.value)
        ),
    )
