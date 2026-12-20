"""Typed choices available for manual definition review."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum, unique
from typing import TYPE_CHECKING, Literal, Self

from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.models import ReferencePackPin
from domain_kernel.reference_packs.domain.contracts import (
    MappingRelation,
    ReferenceAlignment,
    ReferenceDefinition,
)
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.policies.lookup_naming_policy import LookupNamingPolicy
from domain_kernel.shared.domain.validators.definition_body_validation import (
    DefinitionBodyValidation,
)
from domain_kernel.shared.domain.value_objects.definition_support import (
    ProposedSupport,
    Qualification,
    WitnessGroup,
)
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import Evidence, IngestedSource, SourceRevision
from domain_kernel.sources.domain.statements import Person, StatementOrigin, require_statement_time

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from domain_kernel.reference_packs.domain.identifiers.reference_definition_id import (
        ReferenceDefinitionId,
    )
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody


@dataclass(frozen=True, kw_only=True)
class AcceptChanges:
    """Accept the effect captured in the inspected review case."""

    reason: str
    kind: Literal["accept"] = field(default="accept", init=False)

    def __post_init__(self) -> None:
        """Preserve the explicit review action and reason."""
        TextValidation.require_text(value=self.reason, field="Decision reason")
        RuntimeTypeValidation.require_exact(value=self.kind, expected=str, field="Decision kind")
        if self.kind != "accept":
            raise ValueError("Use the accept decision kind")


@dataclass(frozen=True, kw_only=True)
class EditDefinition:
    """Patch specified fields of one exact proposal, preserving identity and lookup name."""

    reason: str
    definition_id: DefinitionId | None = None
    name: str | None = None
    display_name: str | None = None
    meaning: str | None = None
    body: DefinitionBody | None = None
    aliases: Sequence[str] | None = None
    terminology: Terminology | None = None
    target: Definition | None = field(default=None, metadata={"workspace_only": True})
    support: ProposedSupport | None = field(default=None, metadata={"workspace_only": True})
    qualifications: tuple[Qualification, ...] | None = field(
        default=None, metadata={"workspace_only": True, "omit_none": True}
    )
    citation_groups: tuple[WitnessGroup, ...] | None = field(
        default=None, metadata={"workspace_only": True, "omit_none": True}
    )
    evidence: tuple[Evidence, ...] | None = field(
        default=None, metadata={"workspace_only": True, "omit_none": True}
    )
    kind: Literal["edit_definition"] = field(default="edit_definition", init=False)

    def __post_init__(self) -> None:
        """Freeze only supplied fields. Empty collections explicitly clear their field."""
        _check_choice(kind=self.kind, expected="edit_definition", reason=self.reason)
        if self.definition_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.definition_id, expected=DefinitionId, field="Definition identity"
            )
        if self.name is not None:
            LookupNamingPolicy.require_lookup_name(name=self.name)
        if self.body is not None:
            DefinitionBodyValidation.require_definition_body(body=self.body)
        if self.terminology is not None:
            RuntimeTypeValidation.require_exact(
                value=self.terminology, expected=Terminology, field="Terminology"
            )
        if self.aliases is not None:
            object.__setattr__(
                self,
                "aliases",
                SequenceValidation.snapshot_sequence(
                    items=self.aliases, item_type=str, field="Definition aliases"
                ),
            )
        if self.target is not None:
            object.__setattr__(
                self,
                "target",
                Definition.typed_definition(
                    value=self.target, body_type=type(self.target.body), view_type=Definition
                ),
            )
        self._capture_corrections()

    def _capture_corrections(self) -> None:
        if self.support is not None:
            RuntimeTypeValidation.require_exact(
                value=self.support, expected=ProposedSupport, field="Proposed support"
            )
            if self.qualifications is not None or self.citation_groups is not None:
                raise ValueError("Supply replacement support or patch its individual fields.")
        if self.qualifications is not None:
            object.__setattr__(
                self,
                "qualifications",
                SequenceValidation.snapshot_sequence(
                    items=self.qualifications, item_type=Qualification, field="Qualifications"
                ),
            )
        if self.citation_groups is not None:
            object.__setattr__(
                self,
                "citation_groups",
                SequenceValidation.snapshot_sequence(
                    items=self.citation_groups, item_type=WitnessGroup, field="Citation groups"
                ),
            )
        if self.evidence is not None:
            object.__setattr__(
                self,
                "evidence",
                SequenceValidation.snapshot_sequence(
                    items=self.evidence, item_type=Evidence, field="Evidence"
                ),
            )


@dataclass(frozen=True, kw_only=True)
class RejectChanges:
    """Resolve a case by declining its proposed effects."""

    reason: str
    kind: Literal["reject"] = field(default="reject", init=False)

    def __post_init__(self) -> None:
        """Preserve the explicit review action and reason."""
        TextValidation.require_text(value=self.reason, field="Decision reason")
        RuntimeTypeValidation.require_exact(value=self.kind, expected=str, field="Decision kind")
        if self.kind != "reject":
            raise ValueError("Use the reject decision kind")


@dataclass(frozen=True, kw_only=True, init=False)
class MapToReference:
    """An explicit business judgement about an inspected local and reference meaning."""

    local_definition: Definition
    reference_definition: ReferenceDefinition
    reference_pack: ReferencePackPin
    relation: MappingRelation
    reason: str
    kind: Literal["map_to_reference"] = field(default="map_to_reference", init=False)

    def __init__(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        relation: MappingRelation,
        reason: str,
    ) -> None:
        """Bind both exact snapshots and the reference member's containing pack."""
        RuntimeTypeValidation.require_exact(
            value=reference_definition, expected=ReferenceDefinition, field="Reference definition"
        )
        pack = reference_definition.reference_pack
        if pack is None:
            raise ValueError("Inspect a reference definition in its materialized pack")
        self._capture(
            local_definition=local_definition,
            reference_definition=reference_definition,
            reference_pack=pack,
            relation=relation,
            reason=reason,
        )

    def _capture(
        self,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reference_pack: ReferencePackPin,
        relation: MappingRelation,
        reason: str,
    ) -> None:
        RuntimeTypeValidation.require_exact(
            value=relation, expected=MappingRelation, field="Business mapping relation"
        )
        RuntimeTypeValidation.require_exact(
            value=reference_pack, expected=ReferencePackPin, field="Reference mapping pin"
        )
        RuntimeTypeValidation.require_exact(
            value=reference_definition, expected=ReferenceDefinition, field="Reference definition"
        )
        TextValidation.require_text(value=reason, field="Mapping reason")
        inspected = Definition.typed_definition(
            value=local_definition,
            body_type=type(local_definition.body),
            view_type=Definition,
        )
        object.__setattr__(self, "local_definition", inspected)
        object.__setattr__(
            self, "reference_definition", reference_definition.associate(pin=reference_pack)
        )
        object.__setattr__(self, "reference_pack", reference_pack)
        object.__setattr__(self, "relation", relation)
        object.__setattr__(self, "reason", reason)

    @classmethod
    def restore(  # noqa: PLR0913 - Restore every exact stored field.
        cls,
        *,
        local_definition: Definition,
        reference_definition: ReferenceDefinition,
        reference_pack: ReferencePackPin,
        relation: MappingRelation,
        reason: str,
        kind: str,
    ) -> MapToReference:
        """Restore the reference association from the explicit persisted pack pin."""
        if kind != "map_to_reference":
            raise ValueError("Use the declared mapping decision kind")
        restored = cls.__new__(cls)
        restored._capture(  # noqa: SLF001 - Restore the declared inspected record.
            local_definition=local_definition,
            reference_definition=reference_definition,
            reference_pack=reference_pack,
            relation=relation,
            reason=reason,
        )
        return restored

    @property
    def definition_id(self) -> DefinitionId:
        """Return the reviewed local identity."""
        return self.local_definition.id

    @property
    def definition_revision(self) -> int:
        """Return the reviewed local revision."""
        return self.local_definition.revision

    @property
    def reference_id(self) -> ReferenceDefinitionId:
        """Return the exact reference identity."""
        return self.reference_definition.id


@dataclass(frozen=True, kw_only=True)
class ApproveLocalExtension:
    """Review an application-owned definition under its current local scope."""

    definition_id: DefinitionId
    reason: str
    relationships: Sequence[ReferenceAlignment] = ()
    kind: Literal["local_extension"] = field(default="local_extension", init=False)

    def __post_init__(self) -> None:
        """Keep explicit links separate from the local-extension decision itself."""
        RuntimeTypeValidation.require_exact(
            value=self.definition_id, expected=DefinitionId, field="Local extension ID"
        )
        TextValidation.require_text(value=self.reason, field="Extension reason")
        if self.kind != "local_extension":
            raise ValueError("Use the declared local extension decision kind")
        object.__setattr__(
            self,
            "relationships",
            SequenceValidation.snapshot_sequence(
                items=self.relationships,
                item_type=ReferenceAlignment,
                field="Extension relationships",
            ),
        )


@dataclass(frozen=True, kw_only=True)
class MapToDefinition:
    """Assign one source occurrence to an exact inspected local meaning."""

    definition: Definition
    reason: str
    kind: Literal["map_to_definition"] = field(default="map_to_definition", init=False)

    def __post_init__(self) -> None:
        """Capture the exact definition independently of any typed read view."""
        _check_choice(kind=self.kind, expected="map_to_definition", reason=self.reason)
        inspected = Definition.typed_definition(
            value=self.definition,
            body_type=type(self.definition.body),
            view_type=Definition,
        )
        object.__setattr__(self, "definition", inspected)

    @property
    def definition_id(self) -> DefinitionId:
        """Return the inspected local identity."""
        return self.definition.id

    @property
    def definition_revision(self) -> int:
        """Return the inspected local revision."""
        return self.definition.revision


@dataclass(frozen=True, kw_only=True)
class Exclude:
    """Record why the inspected occurrence is outside the selected scope."""

    scope_text: str
    reason: str
    kind: Literal["exclude"] = field(default="exclude", init=False)

    def __post_init__(self) -> None:
        """Retain the reviewed scope and rationale."""
        _check_choice(kind=self.kind, expected="exclude", reason=self.reason)
        TextValidation.require_text(value=self.scope_text, field="Excluded scope")


@dataclass(frozen=True, kw_only=True)
class Defer:
    """Record an unresolved question for the inspected source interpretation."""

    question: str
    reason: str
    kind: Literal["defer"] = field(default="defer", init=False)

    def __post_init__(self) -> None:
        """Retain the open question and rationale."""
        _check_choice(kind=self.kind, expected="defer", reason=self.reason)
        TextValidation.require_text(value=self.question, field="Open question")


@dataclass(frozen=True, kw_only=True)
class KeepNonblockingQuestion:
    """Review an optional open question with its exact scope and rationale."""

    scope_text: str
    reason: str
    kind: Literal["keep_nonblocking_question"] = field(
        default="keep_nonblocking_question", init=False
    )

    def __post_init__(self) -> None:
        """Keep the scope explanation with the decision."""
        _check_choice(kind=self.kind, expected="keep_nonblocking_question", reason=self.reason)
        TextValidation.require_text(value=self.scope_text, field="Question scope")


@unique
class ConfirmationMethod(StrEnum):
    """How the host attributes the confirmation."""

    RECORDED = "recorded"
    AUTHENTICATED = "authenticated"


@dataclass(frozen=True, kw_only=True)
class Confirmation:
    """An attributed confirmation with independently selected evidence."""

    confirmed_by: Person
    method: ConfirmationMethod
    confirmed_at: datetime
    evidence: Sequence[Evidence]
    recorded_by: str
    recorded_at: datetime
    authority: str
    authenticated_actor: str | None = None

    def __post_init__(self) -> None:
        """Check attribution, timestamps, the selected method and its evidence."""
        try:
            RuntimeTypeValidation.require_exact(
                value=self.confirmed_by, expected=Person, field="Confirmer"
            )
            RuntimeTypeValidation.require_exact(
                value=self.method, expected=ConfirmationMethod, field="Confirmation method"
            )
            require_statement_time(value=self.confirmed_at)
            require_statement_time(value=self.recorded_at)
            TextValidation.require_text(value=self.recorded_by, field="Recorder")
            TextValidation.require_text(value=self.authority, field="Confirmation authority")
            evidence = SequenceValidation.snapshot_sequence(
                items=self.evidence, item_type=Evidence, field="Confirmation evidence"
            )
            if self.authenticated_actor is not None:
                TextValidation.require_text(
                    value=self.authenticated_actor, field="Authenticated actor"
                )
        except (TypeError, ValueError):
            raise InvalidDecisionError(
                message="Supply exact confirmation attribution and evidence."
            ) from None
        if (
            not evidence
            or len({item.id for item in evidence}) != len(evidence)
            or self.recorded_at < self.confirmed_at
            or (self.method is ConfirmationMethod.AUTHENTICATED)
            != (self.authenticated_actor is not None)
        ):
            raise InvalidDecisionError(
                message="Check the confirmation method, timestamps and evidence."
            )
        object.__setattr__(self, "evidence", evidence)


@dataclass(frozen=True, kw_only=True)
class AnswerQuestion:
    """Record the host's attributed answer and any separately supplied confirmation."""

    answer: str
    reason: str
    confirmation: Confirmation | None = None
    kind: Literal["answer_question"] = field(default="answer_question", init=False)

    def __post_init__(self) -> None:
        """Validate the explicit answer and its optional confirmation record."""
        _check_choice(kind=self.kind, expected="answer_question", reason=self.reason)
        TextValidation.require_text(value=self.answer, field="Answer")
        if self.confirmation is not None:
            RuntimeTypeValidation.require_exact(
                value=self.confirmation, expected=Confirmation, field="Answer confirmation"
            )


@dataclass(frozen=True, kw_only=True)
class ConfirmStatement:
    """Prepare a confirmation decision over an exact separately captured statement."""

    confirmation: Confirmation
    reason: str
    kind: Literal["confirm_statement"] = field(default="confirm_statement", init=False)

    def __post_init__(self) -> None:
        """Require an explicit confirmation and reason."""
        try:
            _check_choice(kind=self.kind, expected="confirm_statement", reason=self.reason)
            RuntimeTypeValidation.require_exact(
                value=self.confirmation, expected=Confirmation, field="Confirmation"
            )
        except (TypeError, ValueError):
            raise InvalidDecisionError(message="Supply the confirmation and its reason.") from None

    @classmethod
    def from_statement(cls, *, source: IngestedSource, authority: str, reason: str) -> Self:
        """Prepare a decision from the exact captured statement and its citations."""
        if type(source) is not IngestedSource:
            raise InvalidDecisionError(
                message="Select the captured statement returned by ingestion."
            )
        return cls._from_statement(
            revision=source.revision, evidence=source.evidence, authority=authority, reason=reason
        )

    @classmethod
    def _from_statement(
        cls,
        *,
        revision: SourceRevision,
        evidence: Sequence[Evidence],
        authority: str,
        reason: str,
    ) -> Self:
        """Adapt exact statement provenance without reading a clock or retrieving evidence."""
        try:
            RuntimeTypeValidation.require_exact(
                value=revision, expected=SourceRevision, field="Statement revision"
            )
            citations = SequenceValidation.snapshot_sequence(
                items=evidence, item_type=Evidence, field="Statement evidence"
            )
        except (TypeError, ValueError):
            raise InvalidDecisionError(
                message="Select the exact statement and its evidence."
            ) from None
        origin = revision.origin
        if not isinstance(origin, StatementOrigin) or origin.stated_at is None:
            raise InvalidDecisionError(message="Select a statement with a known original time.")
        if not citations or any(
            item.source != revision or item.processing.source != revision for item in citations
        ):
            raise InvalidDecisionError(message="Select evidence from the exact statement revision.")
        return cls(
            reason=reason,
            confirmation=Confirmation(
                confirmed_by=origin.speaker,
                method=ConfirmationMethod.RECORDED,
                confirmed_at=origin.stated_at,
                evidence=citations,
                recorded_by=origin.recorded_by,
                recorded_at=origin.recorded_at,
                authority=authority,
            ),
        )


def _check_choice(*, kind: str, expected: str, reason: str) -> None:
    RuntimeTypeValidation.require_exact(value=kind, expected=str, field="Decision kind")
    if kind != expected:
        raise ValueError("Use the declared decision kind")
    TextValidation.require_text(value=reason, field="Decision reason")


type ContentChangeAction = (
    AcceptChanges
    | EditDefinition
    | MapToDefinition
    | MapToReference
    | ApproveLocalExtension
    | Exclude
)
type ReviewAction = (
    ContentChangeAction
    | RejectChanges
    | Defer
    | KeepNonblockingQuestion
    | AnswerQuestion
    | ConfirmStatement
)
