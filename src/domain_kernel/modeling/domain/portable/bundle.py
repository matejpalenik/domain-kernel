"""Canonical wire 2.0 release and detached verification."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import cached_property
from importlib import import_module
from typing import Literal, Protocol, overload, override, runtime_checkable

from domain_kernel.discovery.domain.identifiers.candidate_id import CandidateId
from domain_kernel.discovery.domain.identifiers.validation_report_id import ValidationReportId
from domain_kernel.modeling.domain.acceptance import (
    AcceptancePolicy,
    validator_fingerprint,
)
from domain_kernel.modeling.domain.bundle_shapes import bundle_schema, parse_wire_record, wire_shape
from domain_kernel.modeling.domain.bundle_validation import BundleValidation
from domain_kernel.modeling.domain.dependencies import dependency_closure, dependency_definitions
from domain_kernel.modeling.domain.enums.definition_origin import DefinitionOrigin
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.enums.model_kind import ModelKind
from domain_kernel.modeling.domain.errors.invalid_bundle_error import InvalidBundleError
from domain_kernel.modeling.domain.errors.unsupported_bundle_version_error import (
    UnsupportedBundleVersionError,
)
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.interchange import (
    JsonSchemaProjection,
    JsonSchemaProjectionFormat,
    LinkmlProjectionFormat,
    ProjectionAssessment,
    ProjectionAuthority,
    ProjectionFormat,
    RdfProjection,
    RdfProjectionFormat,
)
from domain_kernel.modeling.domain.linkml import LinkmlProjection
from domain_kernel.modeling.domain.models import ReferencePackPin
from domain_kernel.modeling.domain.portable.browse import DetachedReads
from domain_kernel.modeling.domain.portable.decisions import check_decisions, decision_index
from domain_kernel.modeling.domain.portable.integrity import invalid
from domain_kernel.modeling.domain.portable.order import (
    ReleaseOrder,
    ordered_content,
    ordered_scope,
    ordered_summary,
)
from domain_kernel.modeling.domain.portable.records import (
    ContributingScope,
    DecisionSummary,
    GroupSummary,
    RetainedContent,
)
from domain_kernel.modeling.domain.portable.scope import check_scopes
from domain_kernel.modeling.domain.portable_json import (
    PortableReadError,
    read_portable_object,
    require_portable_depth,
)
from domain_kernel.modeling.domain.projections import Projection
from domain_kernel.modeling.domain.release_values import Approval, ModelContent, VisibleQuestion
from domain_kernel.publication.domain.identifiers.bundle_id import BundleId
from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
from domain_kernel.reference_packs.domain.coverage import missing_coverage
from domain_kernel.reference_packs.domain.packs import ReferencePack
from domain_kernel.review.domain.identifiers.approval_id import ApprovalId
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.enums.check_outcome import CheckOutcome
from domain_kernel.shared.domain.policies.definition_lifecycle_policy import (
    DefinitionLifecyclePolicy,
)
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.json_value import JsonValue
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation

_MAX_BYTES = 64 * 1024 * 1024
_MAX_DEPTH = 96


@dataclass(frozen=True, kw_only=True)
class PortableCandidate:
    """Only materialized content, applicable judgments and exact dependency pins."""

    id: CandidateId
    scope: ModelScope
    kind: ModelKind
    description: str
    workspace_revision: int
    review_snapshot_version: int
    review_snapshot_hash: ContentHash
    content_hash: ContentHash
    reference_pack: ReferencePackPin | None
    baseline: ModelVersion | None
    dependencies: tuple[ModelVersion, ...]
    dependency_bundles: tuple["DomainModelBundle", ...]
    content: RetainedContent
    decision_summaries: tuple[DecisionSummary | GroupSummary, ...]
    discovery_scopes: tuple[ContributingScope, ...]
    nonblocking_questions: tuple[VisibleQuestion, ...]


@dataclass(frozen=True, kw_only=True)
class AcceptanceObservation:
    """The recorded result for one check, with no free-form diagnostic history."""

    definition_id: DefinitionId
    candidate_hash: ContentHash
    evaluator_fingerprint: ContentHash
    outcome: CheckOutcome


@dataclass(frozen=True, kw_only=True)
class ValidationReceipt:
    """The published result and evaluator identities, independent of private diagnostics."""

    id: ValidationReportId
    scope: ModelScope
    candidate_id: CandidateId
    candidate_hash: ContentHash
    validator_fingerprint: str
    semantic_fingerprints: tuple[str, ...]
    acceptance: tuple[AcceptanceObservation, ...]
    passed: bool


@dataclass(frozen=True, kw_only=True)
class PreparedRelease:
    """One exact inspected candidate and the checks required by its policy."""

    id: PublicationId
    scope: ModelScope
    candidate: PortableCandidate
    reference_pack: ReferencePack | None
    validation: ValidationReceipt
    ready: bool
    policy_fingerprint: str
    allow_reviewed_nonblocking_questions: bool
    prepared_at: datetime
    comparison_base: ModelVersion | None
    requires_host_assertion: bool


@dataclass(frozen=True, kw_only=True)
class HostAssertion:
    """The host reference observed at authorization, without credentials or a signature."""

    id: str
    revision: int
    expires_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class ReleaseApproval(Approval):
    """The publisher's exact intent, including any required external assertion."""

    id: ApprovalId
    version: str
    preparation_hash: ContentHash
    host_assertion: HostAssertion | None


@dataclass(frozen=True, kw_only=True)
class DomainModelBundle(DetachedReads):
    """An independently verifiable release. No workspace or provider is consulted."""

    id: BundleId
    scope: ModelScope
    version: str
    publication: PreparedRelease
    approval: ReleaseApproval
    preparation_hash: ContentHash
    content_hash: ContentHash
    published_at: datetime
    schema_version: Literal["2.0"] = field(default="2.0", init=False)
    semantic_mapping_version: Literal["1.0"] = field(default="1.0", init=False)
    format: Literal["domain-kernel.bundle"] = field(default="domain-kernel.bundle", init=False)

    @property
    @override
    def model_version(self) -> ModelVersion:
        """Return the version label and exact release pin."""
        return ModelVersion(scope=self.scope, version=self.version, content_hash=self.content_hash)

    @property
    def kind(self) -> ModelKind:
        """Return the model intent captured in the release."""
        return self.publication.candidate.kind

    @property
    def description(self) -> str:
        """Return the captured model description."""
        return self.publication.candidate.description

    @property
    @override
    def content(self) -> ModelContent:
        """Return materialized immutable revisions."""
        return self._resolved

    @cached_property
    def _resolved(self) -> ModelContent:
        """Resolve the portable references into inspected definition support."""
        candidate = self.publication.candidate
        return ordered_content(candidate.content).resolve(
            index={
                row.id: row
                for row in candidate.decision_summaries
                if isinstance(row, DecisionSummary)
            }
        )

    @classmethod
    def deserialize(
        cls,
        *,
        payload: bytes | str,
        expected_payload_hash: ContentHash | None = None,
        max_bytes: int = _MAX_BYTES,
    ) -> "DomainModelBundle":
        """Check exact received bytes before interpreting a bounded, closed release."""
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError("Set a positive integer byte limit")
        try:
            raw = read_portable_object(
                payload=payload,
                expected_hash=expected_payload_hash,
                max_bytes=min(max_bytes, _MAX_BYTES),
                resource="bundle",
                max_depth=_MAX_DEPTH,
            )
        except PortableReadError as error:
            raise InvalidBundleError(issues=(error.issue,)) from None
        _header(raw)
        try:
            bundle = _ordered(parse_wire_record(document=raw, record=DomainModelBundle))
            _verify(bundle)
        except InvalidBundleError:
            raise
        except (
            ValueError,
            TypeError,
            ArithmeticError,
            DomainKernelError,
            RecursionError,
            LookupError,
        ):
            raise _shape_error() from None
        return bundle

    def assess_projection(
        self,
        *,
        format: ProjectionFormat,  # noqa: A002 - Public format selector.
        authority: ProjectionAuthority | None = None,
    ) -> ProjectionAssessment:
        """Assess the exact selection without consulting the producing workspace."""
        return _projection_module().assess_projection(
            bundle=self, request=format, authority=authority
        )

    @overload
    def project(
        self, *, format: JsonSchemaProjectionFormat, authority: ProjectionAuthority | None = None
    ) -> JsonSchemaProjection: ...

    @overload
    def project(
        self, *, format: RdfProjectionFormat, authority: ProjectionAuthority | None = None
    ) -> RdfProjection: ...

    @overload
    def project(
        self, *, format: LinkmlProjectionFormat, authority: ProjectionAuthority | None = None
    ) -> LinkmlProjection: ...

    def project(
        self,
        *,
        format: ProjectionFormat,  # noqa: A002 - Public format selector.
        authority: ProjectionAuthority | None = None,
    ) -> Projection:
        """Recheck the format and return a bounded, independently consumable projection."""
        return _projection_module().project(bundle=self, request=format, authority=authority)

    def serialize(self) -> bytes:
        """Recheck the current snapshot before returning canonical UTF-8 bytes."""
        return _validated_bytes(self)

    @classmethod
    def get_json_schema(cls, *, schema_version: str = "2.0") -> str:
        """Return the closed schema for this single supported wire version."""
        _version(schema_version)
        return CanonicalJson.encode(value=bundle_schema(root=cls)).decode("utf-8")


@runtime_checkable
class _ProjectionModule(Protocol):
    def project(
        self,
        *,
        bundle: DomainModelBundle,
        request: ProjectionFormat,
        authority: ProjectionAuthority | None,
    ) -> Projection: ...

    def assess_projection(
        self,
        *,
        bundle: DomainModelBundle,
        request: ProjectionFormat,
        authority: ProjectionAuthority | None,
    ) -> ProjectionAssessment: ...


def _projection_module() -> _ProjectionModule:
    module = import_module("domain_kernel.interchange")
    if not isinstance(module, _ProjectionModule):
        raise TypeError("The built-in projector is unavailable")
    return module


def _version(version: object) -> None:
    if type(version) is not str or version != "2.0":
        raise UnsupportedBundleVersionError


def _header(raw: dict[str, JsonValue]) -> None:
    if raw.get("format") != "domain-kernel.bundle" or type(raw.get("schema_version")) is not str:
        raise invalid("bundle_format", "format", "Include the bundle format and wire version.")
    _version(raw["schema_version"])
    publication = raw.get("publication")
    candidate = publication.get("candidate") if isinstance(publication, dict) else None
    children = candidate.get("dependency_bundles") if isinstance(candidate, dict) else None
    if isinstance(children, list):
        for child in children:
            if isinstance(child, dict):
                _header(child)


def ordered_candidate(candidate: PortableCandidate) -> PortableCandidate:
    """Normalize set-valued fields before issuing or checking any digest."""
    return replace(
        candidate,
        content=ordered_content(candidate.content),
        decision_summaries=tuple(
            ordered_summary(d)
            if isinstance(d, DecisionSummary)
            else replace(
                d, member_decision_ids=tuple(sorted(d.member_decision_ids, key=lambda i: i.value))
            )
            for d in sorted(candidate.decision_summaries, key=lambda d: d.id.value)
        ),
        discovery_scopes=tuple(
            ordered_scope(s)
            for s in sorted(candidate.discovery_scopes, key=lambda s: s.run_id.value)
        ),
        nonblocking_questions=tuple(
            sorted(candidate.nonblocking_questions, key=lambda q: q.id.value)
        ),
        dependencies=ReleaseOrder.dependencies(candidate.dependencies),
        dependency_bundles=tuple(
            _ordered(b)
            for b in sorted(candidate.dependency_bundles, key=lambda b: b.scope.model_id.value)
        ),
    )


def _ordered(bundle: DomainModelBundle) -> "DomainModelBundle":
    pub = bundle.publication
    candidate = pub.candidate
    ordered = ordered_candidate(candidate)
    validation = replace(
        pub.validation,
        acceptance=tuple(sorted(pub.validation.acceptance, key=lambda a: a.definition_id.value)),
    )
    return replace(bundle, publication=replace(pub, candidate=ordered, validation=validation))


def _shape_error() -> InvalidBundleError:
    return invalid("bundle_shape", "publication", "Use the exact declared bundle fields and types.")


def _validated_bytes(bundle: DomainModelBundle) -> bytes:
    RuntimeTypeValidation.require_exact(value=bundle, expected=DomainModelBundle, field="Bundle")
    _version(bundle.schema_version)
    try:
        # Reconstruct through the same closed constructors, even for an in-memory replacement.
        raw = wire_shape(hint=DomainModelBundle).render(bundle)
        if not isinstance(raw, dict):
            raise _shape_error()
        require_portable_depth(document=raw, resource="bundle", max_depth=_MAX_DEPTH)
        ordered = _ordered(parse_wire_record(document=raw, record=DomainModelBundle))
        _verify(ordered)
        payload = CanonicalJson.encode(value=wire_shape(hint=DomainModelBundle).render(ordered))
        if len(payload) > _MAX_BYTES:
            raise invalid("bundle_size", "publication", "Keep the archive within 64 MiB.")
    except InvalidBundleError:
        raise
    except PortableReadError as error:
        raise InvalidBundleError(issues=(error.issue,)) from None
    except (ValueError, TypeError, ArithmeticError, DomainKernelError, RecursionError, LookupError):
        raise _shape_error() from None
    return payload


def require_valid_bundle(*, bundle: DomainModelBundle) -> None:
    """Check all captured relationships and release identities without I/O."""
    _ = _validated_bytes(bundle)


def validate_bundle(*, bundle: DomainModelBundle) -> BundleValidation:
    """Return safe integrity diagnostics without fetching producer state."""
    try:
        require_valid_bundle(bundle=bundle)
    except InvalidBundleError as error:
        return BundleValidation(
            valid=False, schema_version=bundle.schema_version, issues=error.issues
        )
    return BundleValidation(valid=True, schema_version=bundle.schema_version, issues=())


def _wire(value: object) -> JsonValue:
    return wire_shape(hint=type(value)).render(value)


class _ReviewInventory(Protocol):
    """Review fields shared by workspace snapshots and portable candidates."""

    @property
    def decision_summaries(self) -> tuple[DecisionSummary | GroupSummary, ...]: ...

    @property
    def discovery_scopes(self) -> tuple[ContributingScope, ...]: ...

    @property
    def nonblocking_questions(self) -> Sequence[VisibleQuestion]: ...


def review_digest(candidate: _ReviewInventory) -> ContentHash:
    """Bind the applicable reviewed inventory only."""
    return Hashing.hash_json(
        value=(
            "review-v2",
            tuple(map(_wire, candidate.decision_summaries)),
            tuple(map(_wire, candidate.discovery_scopes)),
            tuple(map(_wire, candidate.nonblocking_questions)),
        )
    )


def content_digest(candidate: PortableCandidate) -> ContentHash:
    """Bind the exact reviewed meaning and dependency pins."""
    return Hashing.hash_json(
        value=(
            "candidate-v2",
            _wire(candidate.scope),
            candidate.kind.value,
            candidate.description,
            _wire(candidate.reference_pack),
            _wire(candidate.baseline),
            tuple(map(_wire, candidate.dependencies)),
            _wire(candidate.content),
            candidate.review_snapshot_hash.value,
        )
    )


def preparation_digest(pub: PreparedRelease) -> ContentHash:
    """Identify the exact immutable release being inspected."""
    return Hashing.hash_json(value=("preparation-v2", _wire(pub)))


def release_digest(bundle: DomainModelBundle) -> ContentHash:
    """Bind the approved intent without including its own digest."""
    return Hashing.hash_json(
        value=(
            "release-v2",
            bundle.id.value,
            _wire(bundle.scope),
            bundle.version,
            bundle.preparation_hash.value,
            _wire(bundle.approval),
            _wire(bundle.published_at),
        )
    )


def _identities(bundle: DomainModelBundle) -> None:
    pub = bundle.publication
    candidate = pub.candidate
    if review_digest(candidate) != candidate.review_snapshot_hash:
        raise invalid(
            "review_hash", "review_snapshot_hash", "Restore the retained review inventory."
        )
    if content_digest(candidate) != candidate.content_hash:
        raise invalid("candidate_hash", "content_hash", "Restore the inspected candidate.")
    if preparation_digest(pub) != bundle.preparation_hash:
        raise invalid("preparation_hash", "preparation_hash", "Restore the inspected preparation.")
    if release_digest(bundle) != bundle.content_hash:
        raise invalid("bundle_hash", "content_hash", "Retrieve the exact release.")


def _authorization(bundle: DomainModelBundle) -> None:
    pub = bundle.publication
    candidate = pub.candidate
    approval = bundle.approval
    report = pub.validation
    TextValidation.require_text(value=bundle.version, field="Business version")
    TextValidation.require_text(value=candidate.description, field="Model description")
    assertion = approval.host_assertion
    if pub.requires_host_assertion != (assertion is not None) or (
        assertion is not None
        and (
            not assertion.id.strip()
            or assertion.revision < 1
            or (assertion.expires_at is not None and assertion.expires_at <= bundle.published_at)
        )
    ):
        raise invalid(
            "host_assertion", "host_assertion", "Retain the required current host reference."
        )
    base = pub.comparison_base
    if base != candidate.baseline and (
        base is None or base.scope != bundle.scope or base.version == bundle.version
    ):
        raise invalid(
            "comparison_base", "comparison_base", "Bind the predecessor or the initial baseline."
        )
    if not (
        approval.version == bundle.version
        and approval.preparation_hash == bundle.preparation_hash
        and bundle.scope == pub.scope == candidate.scope == report.scope == approval.scope
        and approval.publication_id == pub.id
        and approval.validation_id == report.id
        and candidate.id == approval.candidate_id == report.candidate_id
        and candidate.content_hash == approval.candidate_hash == report.candidate_hash
        and approval.policy_fingerprint == pub.policy_fingerprint
        and approval.workspace_revision == candidate.workspace_revision
        and approval.review_snapshot_version == candidate.review_snapshot_version
        and pub.prepared_at <= approval.approved_at <= bundle.published_at
    ):
        raise invalid(
            "approval_binding", "approval", "Authorize this exact preparation and validation."
        )
    if not (
        pub.ready
        and report.passed
        and (pub.allow_reviewed_nonblocking_questions or not candidate.nonblocking_questions)
        and report.validator_fingerprint
        == validator_fingerprint(semantic=report.semantic_fingerprints)
        and len(set(report.semantic_fingerprints)) == len(report.semantic_fingerprints)
        and all(name.strip() for name in report.semantic_fingerprints)
    ):
        raise invalid(
            "validation_binding", "validation", "Retain the exact passed checks and policy."
        )


def _acceptance(bundle: DomainModelBundle) -> None:
    """Reproduce core results without invoking optional semantic validators."""
    candidate_hash = bundle.publication.candidate.content_hash
    definitions = bundle.content.definitions
    results = AcceptancePolicy.evaluate_definitions(
        definitions=definitions, candidate_hash=candidate_hash
    )
    expected = tuple(
        AcceptanceObservation(
            definition_id=result.definition_id,
            candidate_hash=result.candidate_hash,
            evaluator_fingerprint=result.evaluator_fingerprint,
            outcome=result.outcome,
        )
        for result in results
    )
    _, blockers = AcceptancePolicy.evaluate_acceptance(
        definitions=definitions, results=results, candidate_hash=candidate_hash
    )
    if blockers or bundle.publication.validation.acceptance != expected:
        raise invalid(
            "acceptance_binding", "acceptance", "Retain one matching result per active check."
        )


def _definitions(bundle: DomainModelBundle) -> None:
    candidate = bundle.publication.candidate
    active = candidate.content.definitions
    retired = candidate.content.retired_definitions
    combined = (*active, *retired)
    if (
        not active
        or len({d.name for d in combined}) != len(combined)
        or len({d.id for d in combined}) != len(combined)
        or any(d.status is not DefinitionStatus.APPROVED or d.replacement_ids for d in active)
        or any(d.status is not DefinitionStatus.RETIRED for d in retired)
    ):
        raise invalid(
            "definition_inventory",
            "definitions",
            "Separate unique active definitions and exact tombstones.",
        )
    lineage = [d.baseline_definition_id for d in combined if d.baseline_definition_id is not None]
    baseline = candidate.baseline
    if (
        (baseline is None and lineage)
        or len(set(lineage)) != len(lineage)
        or (
            baseline is not None
            and (
                baseline.scope == bundle.scope
                or baseline.scope.project_id != bundle.scope.project_id
            )
        )
        or any(
            (d.origin is DefinitionOrigin.BASELINE) != (d.baseline_definition_id is not None)
            for d in combined
        )
    ):
        raise invalid("baseline_lineage", "baseline", "Retain a consistent direct baseline.")
    try:
        content = bundle.content
    except KeyError:
        raise invalid(
            "decision_missing", "decision_summaries", "Resolve every referenced decision."
        ) from None
    except (ValueError, TypeError, DomainKernelError):
        raise invalid(
            "support_binding", "support", "Restore exact reviewed meaning, witnesses and revision."
        ) from None
    if not DefinitionLifecyclePolicy.valid_replacement_history(
        active=content.definitions, retired=content.retired_definitions
    ):
        raise invalid(
            "definition_inventory",
            "definitions",
            "Retain distinct, acyclic replacements of the same kind.",
        )


def _graph(bundle: DomainModelBundle) -> None:
    pub = bundle.publication
    candidate = pub.candidate
    children = candidate.dependency_bundles
    if tuple(child.model_version for child in children) != candidate.dependencies:
        raise invalid("dependency_pin", "dependencies", "Supply exactly the pinned archives.")
    pack = pub.reference_pack
    if (None if pack is None else pack.pin) != candidate.reference_pack:
        raise invalid("reference_pin", "reference_pack", "Supply the selected reference pack.")
    archives = (bundle, *dependency_closure(scope=bundle.scope, bundles=children))
    issues = ShapeGraphValidationPolicy.validate_model_shapes(
        scope=bundle.scope,
        definitions=(*bundle.content.definitions, *bundle.content.retired_definitions),
        dependencies=dependency_definitions(scope=bundle.scope, bundles=children),
        ontologies=tuple(
            o
            for b in archives
            if b.publication.reference_pack is not None
            for o in b.publication.reference_pack.ontologies
        ),
    )
    if issues or missing_coverage(dispositions=bundle.content.reference_dispositions, pack=pack):
        raise invalid(
            "definition_closure", "definitions", "Resolve all required definitions and coverage."
        )


def _verify(bundle: DomainModelBundle) -> None:
    """Check every distinct archive, including shared transitive dependencies."""
    children = dependency_closure(
        scope=bundle.scope, bundles=bundle.publication.candidate.dependency_bundles
    )
    for release in (*reversed(children), bundle):
        _authorization(release)
        pub = release.publication
        candidate = pub.candidate
        index = decision_index(rows=candidate.decision_summaries, prepared_at=pub.prepared_at)
        _definitions(release)
        _acceptance(release)
        check_decisions(
            content=candidate.content,
            index=index,
            pack=pub.reference_pack,
            questions=candidate.nonblocking_questions,
        )
        check_scopes(
            content=candidate.content,
            index=index,
            scopes=candidate.discovery_scopes,
            questions=candidate.nonblocking_questions,
        )
        _graph(release)
        _identities(release)
