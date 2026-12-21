"""Canonicalize set-valued inventories, preserving semantic order and duplicates for checks."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from domain_kernel.shared.domain.value_objects.attribution_selector import digest, normalized_body

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.portable.records import (
        ContributingScope,
        DecisionSummary,
        RetainedContent,
        RetainedRevision,
        ReviewedSupport,
    )
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.value_objects.definition_support import (
        AttributionException,
        DefinitionSupport,
    )
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.shared.domain.value_objects.source_alignment import SourceAlignment


class ReleaseOrder:
    """Canonical set order shared by workspace comparison and wire serialization."""

    @staticmethod
    def revision[T: (RetainedRevision, Definition)](item: T) -> T:
        """Compare and publish the same sets while preserving rule and decision order."""
        support = item.support
        if support is not None:
            children = tuple(
                ReleaseOrder._assertion(child)
                for child in sorted(support.exceptions, key=lambda c: digest(c.selector).value)
            )
            support = replace(ReleaseOrder._assertion(support), exceptions=children)
        return replace(
            item,
            body=normalized_body(item.body),
            support=support,
            replacement_ids=tuple(sorted(item.replacement_ids, key=lambda i: i.value)),
            evidence=tuple(sorted(item.evidence, key=lambda e: e.id.value)),
        )

    @staticmethod
    def alignment(item: SourceAlignment) -> SourceAlignment:
        """Use citation identity independently of capture order."""
        return replace(item, evidence=tuple(sorted(item.evidence, key=lambda e: e.id.value)))

    @staticmethod
    def dependencies(pins: Sequence[ModelVersion]) -> tuple[ModelVersion, ...]:
        """Order the exact direct pins by model identity."""
        return tuple(sorted(pins, key=lambda p: p.scope.model_id.value))

    @staticmethod
    def _assertion[T: (ReviewedSupport, DefinitionSupport, AttributionException)](claim: T) -> T:
        groups = tuple(
            replace(group, witnesses=tuple(sorted(group.witnesses, key=lambda w: w.id.value)))
            for group in claim.evidence
        )
        return replace(
            claim,
            qualifications=tuple(sorted(claim.qualifications, key=lambda q: digest(q).value)),
            evidence=tuple(sorted(groups, key=lambda g: digest(g).value)),
        )


def ordered_content(content: RetainedContent) -> RetainedContent:
    """Preserve body sequences, decision order and field semantics fixed by #79."""
    return replace(
        content,
        definitions=tuple(
            ReleaseOrder.revision(d) for d in sorted(content.definitions, key=lambda d: d.id.value)
        ),
        retired_definitions=tuple(
            ReleaseOrder.revision(d)
            for d in sorted(content.retired_definitions, key=lambda d: d.id.value)
        ),
        source_alignments=tuple(
            ReleaseOrder.alignment(a)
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
