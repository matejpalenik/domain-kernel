"""Bind successful review events to their exact subject and recorded effect."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC
from typing import TYPE_CHECKING, final

from sqlalchemy import Nullable, select
from sqlalchemy.orm import aliased

from domain_kernel.modeling.domain.snapshots import DecisionRecord
from domain_kernel.review.domain.decisions import RejectChanges
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.infrastructure.rows.case_head import _CaseHead
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.review.infrastructure.rows.decision import _Decision

type DecisionKey = tuple[str, str, str]
type _CaseEffect = tuple[str, int | None, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionEvent:
    """Only the evidence required to identify this event within a review family."""

    row: AuditRow
    digest: str
    before: _CaseEffect | None
    after: _CaseEffect | None
    definitions: tuple[tuple[int, str, int | None, str], ...]

    @classmethod
    def from_effects(
        cls, *, event: AuditRow, decision: EffectRow, effects: list[EffectRow]
    ) -> DecisionEvent | None:
        """Only a successful decision with its effect in the expected slot can attest a case."""
        if (
            event.action != AuditAction.DECIDE_REVIEW.value
            or event.outcome != AuditOutcome.SUCCEEDED.value
            or decision.group != "after"
            or decision.revision is not None
            or decision.position != (1 if event.parent_id is None else 0)
        ):
            return None
        cases: dict[str, _CaseEffect] = {}
        definitions: list[tuple[int, str, int | None, str]] = []
        for effect in effects:
            if effect.kind == "DecisionId":
                continue
            if effect.kind == "ReviewCaseId" and event.parent_id is None:
                if effect.position == 0:
                    cases[effect.group] = (effect.identity, effect.revision, effect.content_hash)
            elif effect.kind == "DefinitionId" and effect.group == "after":
                definitions.append(
                    (effect.position, effect.identity, effect.revision, effect.content_hash)
                )
            else:
                return None
        return cls(
            row=event,
            digest=decision.content_hash,
            before=cases.get("before"),
            after=cases.get("after"),
            definitions=tuple(definitions),
        )

    def matches(self, *, decision: DecisionRecord, row: _Decision) -> bool:
        """Check attribution even when a different event contains the correct digest."""
        # Parent records summarize the whole plan. The corresponding definition
        # effects occur once, on the owning members, in application order.
        definitions = (
            value
            for change in decision.applied_changes.changes
            if decision.change_plan is None
            for value in change.after
        )
        start = 1 if decision.group_decision_id is not None else 2
        expected = [
            (
                index,
                value.id.value,
                value.revision,
                Hashing.hash_bytes(content=RecordCodec.encode(value=value)).value,
            )
            for index, value in enumerate(definitions, start=start)
        ]
        return (
            self.definitions == tuple(expected)
            and self.row.actor == decision.actor
            and self.row.reason == decision.action.reason
            and self.row.recorded_at == decision.recorded_at.astimezone(UTC).isoformat()
            and self.digest == Hashing.hash_bytes(content=row.content).value
            and (self.row.parent_id is None) == (decision.group_decision_id is None)
        )


@final
class DecisionAudit:
    """Index scoped events in append order, including each parent's ordered children."""

    def __init__(self) -> None:
        """Collect references local to this snapshot."""
        self.events: dict[DecisionKey, DecisionEvent] = {}
        self.children: dict[str, list[str]] = defaultdict(list)
        self._advances: dict[int, bool] = {}
        self.unbound: dict[DecisionKey, set[str]] = defaultdict(set)
        self.reservations: dict[tuple[str, str, str, int], tuple[str, str]] = {}

    @classmethod
    async def load(
        cls, *, session: AsyncSession, project: str | None, model: str | None
    ) -> DecisionAudit:
        """Distinguish each event's primary case from its other effects."""
        decision = (AuditRow.action == AuditAction.DECIDE_REVIEW.value) & (
            AuditRow.outcome == AuditOutcome.SUCCEEDED.value
        )
        reserved = (
            (AuditRow.action == AuditAction.PROPOSE_CHANGE.value)
            & (AuditRow.outcome == AuditOutcome.SUCCEEDED.value)
            & (EffectRow.group == "after")
            & (EffectRow.kind == "ReviewCaseId")
            & (EffectRow.position >= 1)
        )
        # Select the whole event even if its action or outcome is wrong. The
        # primary case effects may be the only remaining link to a lost decision.
        candidate = aliased(EffectRow)
        has_decision = (
            select(candidate.event)
            .where(candidate.event == AuditRow.number, candidate.kind == "DecisionId")
            .exists()
        )
        query = (
            select(AuditRow, Nullable(EffectRow))
            .outerjoin(EffectRow, EffectRow.event == AuditRow.number)
            .where(decision | reserved | has_decision)
            .order_by(AuditRow.number, EffectRow.position, EffectRow.group)
        )
        if project is not None:
            query = query.where(AuditRow.project_id == project)
        if model is not None:
            query = query.where(AuditRow.model_id == model)
        audit = cls()
        effects = await session.stream(query)
        previous: AuditRow | None = None
        group: list[EffectRow] = []
        async for event, effect in effects.yield_per(64):
            if previous is not None and previous.number != event.number:
                audit._record(event=previous, effects=group)
                group.clear()
            previous = event
            if effect is not None:
                group.append(effect)
        if previous is not None:
            audit._record(event=previous, effects=group)
        return audit

    def _record(self, *, event: AuditRow, effects: list[EffectRow]) -> None:
        decisions = [item for item in effects if item.kind == "DecisionId"]
        model = event.model_id
        if model is None:
            raise StoredRecords.mismatch(expected=DecisionRecord, identifier=event.id)
        if event.action == AuditAction.PROPOSE_CHANGE.value and not decisions:
            parent = effects[0]
            for member in effects[1:]:
                if parent.position == 1 and member.revision is not None:
                    subject = event.project_id, model, member.identity, member.revision
                    self.reservations[subject] = parent.identity, member.content_hash
            return
        if len(decisions) == 1:
            (decision,) = decisions
            key = event.project_id, model, decision.identity
            entry = DecisionEvent.from_effects(event=event, decision=decision, effects=effects)
            if entry is not None and key not in self.events:
                self.events[key] = entry
                if event.parent_id is not None:
                    self.children[event.parent_id].append(decision.identity)
                return

        # Keep both ends of a broken link. The case may still identify a missing
        # decision, or the decision may be all that remains of a retagged event.
        cases = {
            effect.identity
            for effect in effects
            if effect.kind == "ReviewCaseId" and effect.position == 0
        }
        for identity in [item.identity for item in decisions] or [event.id]:
            self.unbound[event.project_id, model, identity].update(cases)

    def decision_advance(self, *, event: DecisionEvent, decision: DecisionRecord) -> None:
        """Coordinated rejection releases reservations. A manual rejection changes no revision."""
        self._advances[event.row.number] = decision.group_decision_id is None and (
            decision.change_plan is not None or not isinstance(decision.action, RejectChanges)
        )

    async def legacy_revisions(
        self, *, session: AsyncSession, project: str | None, model: str | None
    ) -> dict[int, int | DecisionKey]:
        """Recover revisions for WS-1 decisions that predate exact receipt commitments.

        Only the first effect identifies a proposal. A plan uses a plan ID, while
        confirmation and pack reservations use their original case kind. Standalone
        reference alignment proposals do not create an alignment or move the head.
        """
        event, effect, case = AuditRow, EffectRow, _CaseHead
        query = (
            select(event.number, event.project_id, event.model_id)
            .join(effect, effect.event == event.number)
            .outerjoin(
                case,
                (case.project_id == event.project_id)
                & (case.model_id == event.model_id)
                & (case.id == effect.identity)
                & (effect.kind == "ReviewCaseId"),
            )
            .where(
                event.outcome == AuditOutcome.SUCCEEDED.value,
                effect.group == "after",
                effect.position == 0,
                (event.action == AuditAction.REOPEN_REVIEW_CASE.value)
                | (
                    (event.action == AuditAction.PROPOSE_ALIGNMENT.value)
                    & (effect.kind == "AlignmentId")
                )
                | (
                    (event.action == AuditAction.PROPOSE_CHANGE.value)
                    & (
                        (effect.kind == "ChangePlanId")
                        | case.kind.in_(
                            (CaseKind.CONFIRMATION.value, CaseKind.REFERENCE_PACK_CHANGE.value)
                        )
                    )
                ),
            )
        )
        if project is not None:
            query = query.where(event.project_id == project)
        if model is not None:
            query = query.where(event.model_id == model)
        advances: list[tuple[int, str, str]] = []
        for number, owner, subject in await session.execute(query):
            if subject is not None:
                advances.append((number, owner, subject))
        totals: dict[tuple[str, str], int] = defaultdict(int)
        revisions: dict[int, int | DecisionKey] = {}
        incomplete: dict[tuple[str, str], DecisionKey] = {}
        ordered = iter(sorted(advances))
        step = next(ordered, None)
        for key, entry in self.events.items():
            while step is not None and step[0] <= entry.row.number:
                totals[step[1], step[2]] += 1
                step = next(ordered, None)
            scope = key[0], key[1]
            number = entry.row.number
            if number in self._advances:
                totals[scope] += int(self._advances[number])
            elif entry.row.parent_id is None:
                # A missing decision is not evidence that the workspace stood still.
                _ = incomplete.setdefault(scope, key)
            revisions[number] = incomplete.get(scope, totals[scope])
        return revisions
