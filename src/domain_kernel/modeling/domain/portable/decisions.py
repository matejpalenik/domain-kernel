"""Reach authority from the retained revisions, never from supplied history alone."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.portable.integrity import invalid
from domain_kernel.modeling.domain.portable.records import DecisionSummary, GroupSummary
from domain_kernel.shared.domain.enums.reference_disposition_kind import ReferenceDispositionKind
from domain_kernel.shared.domain.enums.source_disposition import SourceDisposition
from domain_kernel.shared.domain.value_objects.definition_support import (
    AuthoredOrigin,
    QualificationKind,
)

if TYPE_CHECKING:
    from datetime import datetime

    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.modeling.domain.portable.records import (
        RetainedContent,
        RetainedRevision,
    )
    from domain_kernel.modeling.domain.release_values import VisibleQuestion
    from domain_kernel.reference_packs.domain.identifiers.reference_definition_id import (
        ReferenceDefinitionId,
    )
    from domain_kernel.reference_packs.domain.packs import ReferencePack
    from domain_kernel.review.domain.identifiers.decision_id import DecisionId
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.models import Evidence


type Index = dict[DecisionId, DecisionSummary]


def decision_index(
    *, rows: tuple[DecisionSummary | GroupSummary, ...], prepared_at: datetime
) -> Index:
    """Reject duplicate authority before any reference can resolve through an index."""
    if len({d.id for d in rows}) != len(rows) or len(
        {(d.case_id, d.case_version) for d in rows}
    ) != len(rows):
        raise invalid(
            "decision_duplicate",
            "decision_summaries",
            "Supply each reviewed case version and decision once.",
        )
    index = {d.id: d for d in rows if isinstance(d, DecisionSummary)}
    _groups(index, {d.id: d for d in rows if isinstance(d, GroupSummary)})
    for row in index.values():
        prior = row.action == "prior_accept"
        if (
            row.at > prepared_at
            or row.case_version < 1
            or row.revision < 1
            or not row.actor.strip()
            or (row.reason is None) != prior
            or (row.reason is not None and not row.reason.strip())
            or (row.action == "confirm_statement") != bool(row.confirmation_evidence)
            or (row.action not in ("accept", "mapped", "local_extension") and row.attempts)
        ):
            raise invalid(
                "decision_binding",
                "decision_summaries",
                "Retain only applicable, attributed judgments.",
            )
    return index


def _groups(index: Index, groups: dict[DecisionId, GroupSummary]) -> None:
    linked: dict[DecisionId, set[DecisionId]] = {}
    for row in index.values():
        key = row.group_decision_id
        if key is None:
            continue
        parent = groups.get(key)
        if (
            parent is None
            or parent.case_version < 1
            or parent.at != row.at
            or parent.actor != row.actor
            or row.action == "prior_accept"
        ):
            raise invalid(
                "group_binding", "group_decision_id", "Resolve the exact coordinated review."
            )
        linked.setdefault(key, set()).add(row.id)
    if linked.keys() != groups.keys() or any(
        len(group.member_decision_ids) != len(linked[group.id])
        or set(group.member_decision_ids) != linked[group.id]
        for group in groups.values()
    ):
        raise invalid(
            "group_binding", "member_decision_ids", "Keep only the released members of each group."
        )


def _check_retirement(
    *,
    approval: DecisionSummary,
    retirement: DecisionSummary | None,
    restored_at: datetime | None = None,
) -> None:
    """A retirement advances the revision while preserving the last approved meaning."""
    if (
        retirement is None
        or retirement.action != "retire"
        or retirement.definition_id != approval.definition_id
        or retirement.revision != approval.revision + 1
        or retirement.before != approval.after
        or retirement.after is not None
        or retirement.supersedes is not None
        or retirement.at < approval.at
        or (restored_at is not None and retirement.at > restored_at)
    ):
        raise invalid(
            "retirement_binding",
            "retired_definitions" if restored_at is None else "decision_ids",
            "Retain the retirement after its approval.",
        )


def _check_lineage(
    *, current: DecisionSummary, history: tuple[DecisionId, ...], index: Index, copied: bool
) -> None:
    """Follow approval links backwards, consuming the intervening retirement on restoration."""
    remaining = reversed(history)
    while current.supersedes is not None:
        prior = index.get(current.supersedes)
        if (
            prior is None
            or prior.action != "prior_accept"
            or prior.definition_id != current.definition_id
            or current.revision - prior.revision not in (1, 2)
            or prior.at > current.at
            or prior.after is None
            or prior.after != current.before
        ):
            raise invalid(
                "decision_lineage", "supersedes", "Resolve the exact preceding accepted revision."
            )
        if current.revision == prior.revision + 2:
            key = next(remaining, None)
            if key is None or key == prior.id:
                raise invalid(
                    "decision_lineage", "decision_ids", "Retain the retirement before restoration."
                )
            _check_retirement(approval=prior, retirement=index.get(key), restored_at=current.at)
        if next(remaining, None) != prior.id:
            raise invalid(
                "decision_closure", "decision_ids", "Keep the preceding approvals in order."
            )
        current = prior
    # A baseline reserves local revision one with a direct source pin and no local
    # authority. Its first local approval must inspect and bind that copied meaning.
    if (current.revision, current.before is not None) != ((2, True) if copied else (1, False)):
        raise invalid(
            "decision_lineage", "before", "Bind changed meaning to its preceding revision."
        )
    if next(remaining, None) is not None:
        raise invalid(
            "decision_closure", "decision_ids", "Include only the required approval lineage."
        )


def _history(item: RetainedRevision, index: Index) -> tuple[DecisionId, ...]:
    support = item.support
    rows = [index[key] for key in support.decision_ids]
    approval = rows[-1]
    if any(
        row.definition_id != item.id or row.revision != support.revision or row.at > approval.at
        for row in rows
    ):
        raise invalid(
            "decision_binding",
            "decision_summaries",
            "Bind each receipt to its exact subject and revision.",
        )
    if any(row.before is not None or row.supersedes is not None for row in rows[:-1]):
        raise invalid(
            "decision_lineage", "supersedes", "Keep confirmation independent of acceptance."
        )
    for claim in (support, *support.exceptions):
        if (isinstance(claim.origin, AuthoredOrigin) and claim.origin.at > approval.at) or any(
            q.kind in (QualificationKind.UNKNOWN, QualificationKind.CONTESTED)
            for q in claim.qualifications
        ):
            raise invalid(
                "support_binding", "support", "Retain resolved assertions at approval time."
            )
    # Definition construction already verified the suffix of current support receipts.
    history = item.decision_ids
    if item.status is DefinitionStatus.RETIRED:
        _check_retirement(approval=approval, retirement=index.get(history[-1]))
        history = history[:-1]
    _check_lineage(
        copied=item.baseline_definition_id is not None,
        current=approval,
        history=history[: -len(support.decision_ids)],
        index=index,
    )
    return item.decision_ids


def _mapping(
    item: RetainedRevision | None,
    row: DecisionSummary | None,
    *,
    revision: int | None,
    action: str,
    reason: str,
) -> DecisionId:
    if (
        item is None
        or row is None
        or row.action != action
        or row.reason != reason
        or row.definition_id != item.id
        or row.revision != revision
        or revision != item.revision
        or row.after != item.support.content_digest
        or (action != "accept" and (row.before is not None or row.supersedes is not None))
    ):
        raise invalid(
            "mapping_binding", "content", "Bind the reviewed mapping to the exact active revision."
        )
    return row.id


def _mappings(
    content: RetainedContent, index: Index, pack: ReferencePack | None
) -> set[DecisionId]:
    active = {d.id: d for d in content.definitions}
    reached: set[DecisionId] = set()
    if pack is not None and not pack.validate().valid:
        raise invalid("reference_pin", "reference_pack", "Supply an intact reference pack.")
    known: set[ReferenceDefinitionId] = (
        set()
        if pack is None
        else {
            item.id
            for item in (*pack.definitions, *(d for p in pack.patterns for d in p.definitions))
        }
    )
    for choice in content.reference_dispositions:
        if (
            pack is None
            or choice.reference_pack != pack.pin
            or choice.decision_id is None
            or choice.disposition
            not in (ReferenceDispositionKind.MAPPED, ReferenceDispositionKind.LOCAL_EXTENSION)
            or (choice.alignment is not None)
            != (choice.disposition is ReferenceDispositionKind.MAPPED)
            or (choice.alignment is not None and choice.alignment.reference_id not in known)
        ):
            raise invalid(
                "mapping_binding",
                "reference_dispositions",
                "Resolve the mapped reference or extension.",
            )
        reached.add(
            _mapping(
                active.get(choice.definition_id),
                index.get(choice.decision_id),
                revision=choice.definition_revision,
                action=choice.disposition.value,
                reason=choice.rationale,
            )
        )
    occurrences = _source_mappings(content, index, active)
    if (
        len(reached) != len(content.reference_dispositions)
        or len({c.definition_id for c in content.reference_dispositions}) != len(reached)
        or reached & occurrences
    ):
        raise invalid("mapping_binding", "content", "Supply each effective mapping once.")
    return reached | occurrences


def _citations(content: RetainedContent) -> None:
    inventory: dict[EvidenceId, Evidence] = {}
    for owner in (*content.definitions, *content.retired_definitions, *content.source_alignments):
        if len({e.id for e in owner.evidence}) != len(owner.evidence) or any(
            inventory.setdefault(e.id, e) != e for e in owner.evidence
        ):
            raise invalid("mapping_binding", "evidence", "Keep each citation identity unambiguous.")


def _source_mappings(
    content: RetainedContent, index: Index, active: dict[DefinitionId, RetainedRevision]
) -> set[DecisionId]:
    _citations(content)
    # One acceptance or mapping may resolve several inspected occurrences.
    inspected = {(row.id, link.proposal_id) for row in index.values() for link in row.attempts}
    if len({a.proposal_id for a in content.source_alignments}) != len(content.source_alignments):
        raise invalid("mapping_binding", "source_alignments", "Map each occurrence once.")
    reached: set[DecisionId] = set()
    for alignment in content.source_alignments:
        item = None if alignment.definition_id is None else active.get(alignment.definition_id)
        if (
            item is None
            or alignment.decision_id is None
            or alignment.disposition is not SourceDisposition.MAPPED
        ):
            raise invalid(
                "mapping_binding", "source_alignments", "Include only effective mapped occurrences."
            )
        key = _mapping(
            item,
            index.get(alignment.decision_id),
            revision=alignment.definition_revision,
            action="accept" if alignment.decision_id == item.support.decision_ids[-1] else "mapped",
            reason=alignment.rationale,
        )
        if (key, alignment.proposal_id) not in inspected:
            raise invalid(
                "mapping_binding", "source_alignments", "Retain the inspected source occurrence."
            )
        reached.add(key)
    return reached


def check_decisions(
    *,
    content: RetainedContent,
    index: Index,
    pack: ReferencePack | None,
    questions: tuple[VisibleQuestion, ...],
) -> None:
    """Prove a two-way match between retained authority and the single decision inventory."""
    reached = _mappings(content, index, pack)
    for item in (*content.definitions, *content.retired_definitions):
        reached.update(_history(item, index))
    for question in questions:
        row = index.get(question.decision_id)
        if (
            row is None
            or row.action != "keep_nonblocking_question"
            or row.actor != question.reviewer
            or row.reason != question.rationale
            or row.id in reached
            or not question.text.strip()
            or not question.scope_text.strip()
            or row.before is not None
            or row.supersedes is not None
        ):
            raise invalid(
                "question_closure",
                "nonblocking_questions",
                "Supply the attributed optional question once.",
            )
        reached.add(row.id)
    if reached != index.keys():
        raise invalid(
            "decision_closure",
            "decision_summaries",
            "Remove unrelated judgments and private history.",
        )
