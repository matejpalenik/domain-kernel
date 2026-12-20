"""Immutable assertions proposed for review and bound to one definition revision."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from collections.abc import Collection

from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.review.domain.identifiers.decision_id import DecisionId
from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.value_objects.attribution_selector import (
    AttributionPart,
    AttributionSelector,
    digest,
)
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
from domain_kernel.sources.domain.models import Evidence


def _time(value: datetime) -> datetime:
    if type(value) is not datetime or value.utcoffset() is None:
        raise ValueError("support_time_requires_zone")
    try:
        return value.astimezone(UTC)
    except OverflowError as error:
        raise ValueError("invalid_support_time_range") from error


def _items[T](items: tuple[T, ...], kind: type[T]) -> None:
    if type(items) is not tuple or any(type(item) is not kind for item in items):
        raise TypeError("invalid_support_members")


@dataclass(frozen=True, kw_only=True)
class AuthoredOrigin:
    """Positive authoring intent, independent of the reviewer and publisher."""

    actor: str
    at: datetime
    reason: str
    intent: bool

    def __post_init__(self) -> None:
        """Require a dated, accountable choice."""
        TextValidation.require_text(value=self.actor, field="Author")
        TextValidation.require_text(value=self.reason, field="Authoring reason")
        object.__setattr__(self, "at", _time(self.at))
        if self.intent is not True:
            raise ValueError("missing_authoring_intent")


@dataclass(frozen=True, kw_only=True)
class SourcedOrigin:
    """Distinguish a direct reading from an explicitly described inference."""

    basis: EvidenceBasis
    derivation: str | None = None
    run_id: DiscoveryRunId | None = None

    def __post_init__(self) -> None:
        """Require a derivation exactly for inferred assertions."""
        if self.basis is EvidenceBasis.DATA_INFERENCE:
            if self.derivation is None:
                raise ValueError("missing_derivation")
            TextValidation.require_text(value=self.derivation, field="Derivation")
        elif self.basis is not EvidenceBasis.DOCUMENTED or self.derivation is not None:
            raise ValueError("invalid_source_basis")
        if self.run_id is not None and type(self.run_id) is not DiscoveryRunId:
            raise TypeError("invalid_source_run")


@dataclass(frozen=True, kw_only=True)
class ConfirmedOrigin:
    """Identify the subject statement, distinct from separately captured confirmation."""

    statement: EvidenceId

    def __post_init__(self) -> None:
        """Keep the original capture identifiable through the evidence inventory."""
        if type(self.statement) is not EvidenceId:
            raise TypeError("invalid_statement_reference")


class QualificationKind(StrEnum):
    """Material limitations of a reviewed assertion."""

    APPLICABILITY = "applicability"
    INTERVAL = "interval"
    CONDITION = "condition"
    MODALITY = "modality"
    POLARITY = "polarity"
    UNCERTAINTY = "uncertainty"
    UNKNOWN = "unknown"
    CONTESTED = "contested"
    EXCEPTION = "exception"


@dataclass(frozen=True, kw_only=True)
class Qualification:
    """An existing expression, an effective interval, or an otherwise unmodeled clause."""

    kind: QualificationKind
    target: AttributionSelector | None = None
    clause: str | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None

    def __post_init__(self) -> None:
        """Require one representation and nonempty half-open intervals."""
        if type(self.kind) is not QualificationKind:
            raise TypeError("invalid_qualification_kind")
        if self.target is not None:
            if type(self.target) is not AttributionSelector:
                raise TypeError("invalid_qualification_target")
            if self.target.part not in (
                AttributionPart.CONDITION,
                AttributionPart.CONSTRAINT,
                AttributionPart.INCOMING,
                AttributionPart.OUTGOING,
            ):
                raise ValueError("invalid_qualification_target")
        if self.clause is not None:
            TextValidation.require_text(value=self.clause, field="Reviewed qualification")
        if self.kind is QualificationKind.INTERVAL:
            if self.clause is not None or self.target is not None:
                raise ValueError("conflicting_qualification")
            self._check_interval()
        elif (
            (self.clause is None) == (self.target is None)
            or self.valid_from is not None
            or self.valid_until is not None
        ):
            raise ValueError("conflicting_qualification")

    def _check_interval(self) -> None:
        if self.valid_from is None and self.valid_until is None:
            raise ValueError("missing_interval")
        if self.valid_from is not None:
            object.__setattr__(self, "valid_from", _time(self.valid_from))
        if self.valid_until is not None:
            object.__setattr__(self, "valid_until", _time(self.valid_until))
        if (
            self.valid_from is not None
            and self.valid_until is not None
            and self.valid_from >= self.valid_until
        ):
            raise ValueError("invalid_interval")


class WitnessRole(StrEnum):
    """The recorded use of a passage in this assertion."""

    DIRECT = "direct"
    INFERENCE = "inference"
    QUALIFICATION = "qualification"


@dataclass(frozen=True, kw_only=True)
class EvidenceWitness:
    """A reference to an exact citation in the owning definition's inventory."""

    id: EvidenceId
    role: WitnessRole
    citation_digest: ContentHash

    def __post_init__(self) -> None:
        """Require typed identity and use."""
        if (
            type(self.id) is not EvidenceId
            or type(self.role) is not WitnessRole
            or type(self.citation_digest) is not ContentHash
        ):
            raise TypeError("invalid_witness")

    @classmethod
    def cite(
        cls,
        *,
        evidence: Evidence,
        meaning: str,
        role: WitnessRole,
        selector: AttributionSelector | None = None,
    ) -> Self:
        """Pin the exact capture, assertion, selector and witness role without source access."""
        if type(evidence) is not Evidence:
            raise TypeError("invalid_citation")
        TextValidation.require_text(value=meaning, field="Supported meaning")
        return cls(
            id=evidence.id, role=role, citation_digest=digest((evidence, meaning, selector, role))
        )


@dataclass(frozen=True, kw_only=True)
class WitnessGroup:
    """All witnesses are required together. Groups are alternatives."""

    witnesses: tuple[EvidenceWitness, ...]
    selected: bool = True

    def __post_init__(self) -> None:
        """Forbid empty groups and duplicate occurrences."""
        _items(self.witnesses, EvidenceWitness)
        if type(self.selected) is not bool or not self.witnesses:
            raise ValueError("incomplete_witness_group")
        if len({item.id for item in self.witnesses}) != len(self.witnesses):
            raise ValueError("duplicate_witness")


@dataclass(frozen=True, kw_only=True)
class ProposedSupport:
    """Whole-definition support awaiting an applicable review decision."""

    origin: AuthoredOrigin | SourcedOrigin | ConfirmedOrigin
    qualifications: tuple[Qualification, ...] = ()
    evidence: tuple[WitnessGroup, ...] = ()
    exceptions: tuple[AttributionException, ...] = ()

    def __post_init__(self) -> None:
        """Require explicit, unambiguous attribution throughout the inventory."""
        _items(self.exceptions, AttributionException)
        _check_assertion(self)
        targets = {item.selector for item in self.exceptions}
        if len(targets) != len(self.exceptions):
            raise ValueError("duplicate_support_target")
        attributes = {item.key for item in targets if item.part is AttributionPart.ATTRIBUTE}
        if any(
            item.attribute_id is not None and item.attribute_id.value in attributes
            for item in targets
        ):
            raise ValueError("overlapping_support_targets")


@dataclass(frozen=True, kw_only=True)
class AttributionException:
    """Replace support for one selected assertion while retaining parent restrictions."""

    selector: AttributionSelector
    origin: AuthoredOrigin | SourcedOrigin | ConfirmedOrigin
    qualifications: tuple[Qualification, ...] = ()
    evidence: tuple[WitnessGroup, ...] = ()

    def __post_init__(self) -> None:
        """Validate the child independently of the containing support."""
        if type(self.selector) is not AttributionSelector:
            raise TypeError("invalid_support_target")
        _check_assertion(self)


def _check_assertion(claim: ProposedSupport | AttributionException) -> None:
    _items(claim.qualifications, Qualification)
    _items(claim.evidence, WitnessGroup)
    if len(set(claim.qualifications)) != len(claim.qualifications):
        raise ValueError("duplicate_qualification")
    if type(claim.origin) is SourcedOrigin:
        if sum(group.selected for group in claim.evidence) != 1:
            raise ValueError("select_complete_witness_group")
        if len({frozenset(group.witnesses) for group in claim.evidence}) != len(claim.evidence):
            raise ValueError("duplicate_witness_group")
        role = (
            WitnessRole.DIRECT
            if claim.origin.basis is EvidenceBasis.DOCUMENTED
            else WitnessRole.INFERENCE
        )
        for group in claim.evidence:
            roles = {item.role for item in group.witnesses}
            if role not in roles or roles - {role, WitnessRole.QUALIFICATION}:
                raise ValueError("mislabeled_derivation")
    elif type(claim.origin) not in (AuthoredOrigin, ConfirmedOrigin) or claim.evidence:
        raise ValueError("invalid_support_origin")


@dataclass(frozen=True, kw_only=True)
class SupportDecision:
    """A small reference to a committed review, without its private applied change set."""

    id: DecisionId
    case_id: ReviewCaseId
    case_version: int
    actor: str
    at: datetime
    action: str
    reason: str
    before: ContentHash | None
    after: ContentHash
    supersedes: DecisionId | None = None
    confirmation_evidence: tuple[EvidenceId, ...] = ()

    def __post_init__(self) -> None:
        """Require an attributable, versioned review result."""
        object.__setattr__(self, "at", _time(self.at))
        TextValidation.require_text(value=self.actor, field="Reviewer")
        TextValidation.require_text(value=self.reason, field="Review reason")
        _items(self.confirmation_evidence, EvidenceId)
        if (
            type(self.id) is not DecisionId
            or type(self.case_id) is not ReviewCaseId
            or type(self.case_version) is not int
            or self.case_version < 1
        ):
            raise ValueError("invalid_support_decision")
        if type(self.after) is not ContentHash or (
            self.before is not None and type(self.before) is not ContentHash
        ):
            raise ValueError("invalid_decision_digest")
        if self.supersedes is not None and (
            type(self.supersedes) is not DecisionId or self.supersedes == self.id
        ):
            raise ValueError("invalid_supersession")
        if self.action not in ("accept", "confirm_statement") or (
            self.action == "confirm_statement"
        ) != bool(self.confirmation_evidence):
            raise ValueError("invalid_support_action")


@dataclass(frozen=True, kw_only=True)
class DefinitionSupport(ProposedSupport):
    """Reviewed attribution bound to the exact scoped revision and accepted meaning."""

    scope: ModelScope
    definition_id: DefinitionId
    revision: int
    content_digest: ContentHash
    binding_digest: ContentHash
    decisions: tuple[SupportDecision, ...]

    def __post_init__(self) -> None:
        """Require a current approving decision plus any independently recorded confirmation."""
        ProposedSupport.__post_init__(self)
        _items(self.decisions, SupportDecision)
        if (
            type(self.scope) is not ModelScope
            or type(self.definition_id) is not DefinitionId
            or type(self.revision) is not int
            or self.revision < 1
        ):
            raise ValueError("invalid_support_identity")
        confirmed = any(
            isinstance(item.origin, ConfirmedOrigin) for item in (self, *self.exceptions)
        )
        if tuple(item.action for item in self.decisions) != (
            ("confirm_statement", "accept") if confirmed else ("accept",)
        ):
            raise ValueError("missing_support_decision")
        if confirmed and self.decisions[0].case_id == self.decisions[1].case_id:
            raise ValueError("separate_confirmation_case_required")
        if len({item.id for item in self.decisions}) != len(self.decisions) or any(
            item.after != self.content_digest for item in self.decisions
        ):
            raise ValueError("stale_support_decision")
        if type(self.binding_digest) is not ContentHash or self.binding_digest != digest(
            (
                self.scope,
                self.definition_id,
                self.revision,
                self.content_digest,
                self.decisions,
            )
        ):
            raise ValueError("stale_support_binding")

    def effective_qualifications(
        self, *, selector: AttributionSelector
    ) -> tuple[Qualification, ...]:
        """Retain all parent restrictions when inspecting a scoped exception."""
        for child in self.exceptions:
            if child.selector == selector:
                return tuple(dict.fromkeys((*self.qualifications, *child.qualifications)))
        raise ValueError("unknown_support_target")


def has_new_witness(*, groups: tuple[WitnessGroup, ...], before: Collection[EvidenceId]) -> bool:
    """Only newly selected evidence can substantiate a correction."""
    return any(
        witness.id not in before
        for group in groups
        if group.selected
        for witness in group.witnesses
    )
