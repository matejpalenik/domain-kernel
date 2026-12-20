"""Prepare, authorize and compare immutable model releases."""

from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, final
from uuid import uuid4

from domain_kernel.bundles import DomainModelBundle, require_valid_bundle
from domain_kernel.modeling.application.publication_intent import preparation_intent, release_intent
from domain_kernel.modeling.domain.comparison import compare_candidates
from domain_kernel.modeling.domain.portable.bundle import (
    HostAssertion,
    ReleaseApproval,
    preparation_digest,
    release_digest,
)
from domain_kernel.modeling.domain.publications import (
    PreparedPublication,
    require_current_publication,
)
from domain_kernel.modeling.domain.snapshot_integrity import prepared_release, restored_candidate
from domain_kernel.modeling.domain.snapshots import Candidate
from domain_kernel.modeling.domain.validation import ModelReadinessEvaluator
from domain_kernel.publication.domain.authority import (
    AUTHORIZED,
    AuthorizationError,
    PublicationAuthorization,
)
from domain_kernel.publication.domain.errors.publication_blocked_error import (
    PublicationBlockedError,
)
from domain_kernel.publication.domain.identifiers.bundle_id import BundleId
from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
from domain_kernel.review.domain.identifiers.approval_id import ApprovalId
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.audit_record import AuditRecord
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.domain.value_objects.audit_resource import AuditResource
from domain_kernel.shared.domain.value_objects.candidate_pin import CandidatePin
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.audit_id import AuditId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from domain_kernel.modeling.application.compilation_ports import (
        CompilationRepository,
        CompiledSnapshot,
    )
    from domain_kernel.modeling.application.compiler import ModelCompiler
    from domain_kernel.modeling.application.publication_ports import (
        PublicationRepository,
        PublicationTransaction,
    )
    from domain_kernel.modeling.application.validation import CompositeModelValidator
    from domain_kernel.modeling.domain.models import ModelInfo
    from domain_kernel.modeling.domain.snapshots import PublicationRules
    from domain_kernel.shared.application.idempotency.lease import Lease
    from domain_kernel.shared.application.protocols.audit_repository import AuditRepository
    from domain_kernel.shared.application.protocols.idempotency_repository import (
        IdempotencyRepository,
    )
    from domain_kernel.shared.domain.types.snapshot_reference import SnapshotReference
    from domain_kernel.shared.domain.value_objects.change_set import ChangeSet
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
class PublicationService:
    """Coordinate exact captured state and separate host authorization."""

    def __init__(  # noqa: PLR0913 - Inject the narrow bound capabilities.
        self,
        *,
        compiler: ModelCompiler,
        compilation: CompilationRepository,
        publications: PublicationRepository,
        operations: IdempotencyRepository,
        audit: AuditRepository,
        transaction: PublicationTransaction,
        rules: PublicationRules,
        validator: CompositeModelValidator,
    ) -> None:
        """Bind operation capabilities and immutable publication rules."""
        self._compiler = compiler
        self._compilation = compilation
        self._publications = publications
        self._operations = operations
        self._audit = audit
        self._transaction = transaction
        self._rules = rules
        self._validator = validator

    @property
    def _policy(self) -> str:
        authority = self._transaction.authority
        return Hashing.hash_json(
            value=RecordCodec.to_value(
                value=(
                    self._rules,
                    self._validator.fingerprint,
                    authority.level,
                    authority.revision,
                )
            )
        ).value

    async def prepare(
        self,
        *,
        model: ModelInfo,
        actor: str,
        idempotency_key: str | None,
    ) -> PreparedPublication:
        """Capture and compute once, then persist a ready or blocked outcome."""
        request = Invocation.resolve(
            project_id=model.scope.project_id,
            model_id=model.scope.model_id,
            operation="prepare_publication",
            actor=actor,
            key=idempotency_key,
            intent=preparation_intent(scope=model.scope, validator=self._validator.fingerprint),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=request, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "publication":
                    raise StaleStateError(message="Reload the prepared publication")
                publication = await self._publications.preparation(
                    scope=model.scope,
                    publication_id=PublicationId(value=claim.resource_id),
                )
                return PublicationService._ready_or_blocked(publication=publication)
            snapshot = await self._compiler.capture(model=model)
            previous = await self._comparison_base(candidate=snapshot.candidate)
        try:
            publication = await self._evaluate(snapshot=snapshot, previous=previous)
            await self._save_preparation(
                model=model,
                snapshot=snapshot,
                publication=publication,
                request=request,
                lease=claim,
                prior=previous,
            )
        except BaseException:
            # A completed outcome may already be committed even if acknowledgment was lost.
            with suppress(StaleStateError):
                async with self._transaction.begin():
                    await self._operations.release(invocation=request, lease=claim)
            raise
        return PublicationService._ready_or_blocked(publication=publication)

    async def _comparison_base(self, *, candidate: Candidate) -> DomainModelBundle | None:
        previous = await self._publications.latest(scope=candidate.scope)
        if previous is not None or candidate.baseline is None:
            return previous
        return await self._registered(value=candidate.baseline)

    async def _evaluate(
        self,
        *,
        snapshot: CompiledSnapshot,
        previous: DomainModelBundle | None,
    ) -> PreparedPublication:
        candidate = snapshot.candidate
        report = await self._validator.validate(
            candidate=candidate, reference_pack=snapshot.reference_pack
        )
        readiness = ModelReadinessEvaluator(
            validator_fingerprint=self._validator.fingerprint
        ).evaluate(
            candidate=candidate,
            validation=report,
            reference_pack=snapshot.reference_pack,
            review=snapshot.review,
            rules=self._rules,
        )
        changes = compare_candidates(
            before=None if previous is None else restored_candidate(previous),
            after=candidate,
            before_pin=None if previous is None else previous.model_version,
            after_pin=PublicationService._pin(candidate=candidate),
        )
        return PreparedPublication(
            id=PublicationId(value=uuid4().hex),
            scope=candidate.scope,
            candidate=candidate,
            reference_pack=snapshot.reference_pack,
            validation=report,
            readiness=readiness,
            changes=changes,
            policy_fingerprint=self._policy,
            prepared_at=datetime.now(tz=UTC),
            policy_revision=self._transaction.authority.revision,
            requires_host_assertion=self._transaction.authority.level == AUTHORIZED,
            requires_explicit_actor=self._transaction.authority.level > 0,
            allow_reviewed_nonblocking_questions=self._rules.allow_reviewed_nonblocking_questions,
        )

    async def _save_preparation(  # noqa: PLR0913 - Persist the exact capture using its lease.
        self,
        *,
        model: ModelInfo,
        snapshot: CompiledSnapshot,
        publication: PreparedPublication,
        request: Invocation,
        lease: Lease,
        prior: DomainModelBundle | None,
    ) -> None:
        async with self._transaction.begin():
            await self._publications.lock_model(scope=model.scope)
            renewed = await self._operations.renew(invocation=request, lease=lease)
            current = await self._compiler.capture(model=model)
            require_current_publication(
                publication=publication,
                current=current.candidate,
                policy_fingerprint=self._policy,
            )
            if await self._comparison_base(candidate=current.candidate) != prior:
                raise StaleStateError(
                    message="Inspect a fresh comparison with the current publication baseline"
                )
            await self._compilation.add_candidate(snapshot=snapshot)
            await self._compilation.add_report(report=publication.validation)
            await self._publications.add_preparation(publication=publication)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=model.scope.project_id,
                    model_id=model.scope.model_id,
                    action=AuditAction.PREPARE_PUBLICATION,
                    outcome=AuditOutcome.SUCCEEDED if publication.ready else AuditOutcome.BLOCKED,
                    actor=request.actor,
                    recorded_at=publication.prepared_at,
                    before=(),
                    after=(
                        AuditResource(
                            resource_id=publication.id,
                            revision=None,
                            content_hash=Hashing.hash_bytes(
                                content=RecordCodec.encode(value=publication)
                            ),
                        ),
                    ),
                )
            )
            await self._operations.complete(
                invocation=request,
                lease=renewed,
                outcome=OperationOutcome(
                    resource_kind="publication",
                    resource_id=publication.id.value,
                ),
            )

    async def _require_grant(
        self,
        *,
        stored: PreparedPublication,
        approval: PublicationAuthorization | None,
        version: str,
        actor: str,
    ) -> None:
        if stored.requires_host_assertion != (approval is not None):
            raise AuthorizationError
        if approval is not None:
            if (
                approval.actor != actor
                or approval.scope != stored.scope
                or approval.preparation_hash != stored.preparation_hash
                or approval.version != version
                or approval.policy_revision != stored.policy_revision
            ):
                raise AuthorizationError
            await self._transaction.authority.require(grant=approval)
            self._require_unexpired(approval)

    async def publish(  # noqa: PLR0913 - Exact version, actor and reason bind the outcome.
        self,
        *,
        model: ModelInfo,
        publication: PreparedPublication,
        version: str,
        actor: str,
        reason: str,
        idempotency_key: str | None,
        approval: PublicationAuthorization | None = None,
    ) -> DomainModelBundle:
        """Authorize the inspected preparation and commit the version once."""
        RuntimeTypeValidation.require_exact(
            value=publication, expected=PreparedPublication, field="Publication"
        )
        if approval is not None and type(approval) is not PublicationAuthorization:
            raise AuthorizationError
        TextValidation.require_text(value=version, field="Release version")
        TextValidation.require_text(value=reason, field="Release reason")
        if publication.scope != model.scope:
            raise ScopeMismatchError
        invocation = Invocation.resolve(
            project_id=model.scope.project_id,
            model_id=model.scope.model_id,
            operation="publish",
            actor=actor,
            key=idempotency_key,
            intent=release_intent(
                publication=publication, version=version, reason=reason, approval=approval
            ),
        )
        async with self._transaction.begin():
            claim = await self._operations.claim(invocation=invocation, owner=uuid4().hex)
            if isinstance(claim, OperationOutcome):
                if claim.resource_kind != "bundle" or claim.resource_version != version:
                    raise StaleStateError(message="Reload the original published version")
                bundle = await self._publications.bundle(scope=model.scope, version=version)
                if bundle.id.value != claim.resource_id:
                    raise StaleStateError(message="Reload the exact published bundle")
                return bundle
            stored = await self._publications.preparation(
                scope=model.scope,
                publication_id=publication.id,
            )
            # Equal instants can carry different UTC offsets in the exact request bytes.
            prepared_bytes = RecordCodec.encode(value=stored)
            if stored != publication or prepared_bytes != RecordCodec.encode(value=publication):
                raise StaleStateError(message="Reload the exact inspected preparation")
            _ = PublicationService._ready_or_blocked(publication=stored)
            await self._publications.lock_model(scope=model.scope, version=version)
            # Issue a separate READ COMMITTED query after waiting on the parent.
            base = await self._comparison_base(candidate=stored.candidate)
            if (None if base is None else base.model_version) != stored.changes.before:
                raise StaleStateError(message="Inspect the latest release before publishing")
            current = await self._compiler.capture(model=model)
            require_current_publication(
                publication=stored,
                current=current.candidate,
                policy_fingerprint=self._policy,
            )
            await self._require_grant(
                stored=stored, approval=approval, version=version, actor=actor
            )
            bundle = self._authorize(
                publication=stored, version=version, actor=actor, reason=reason, grant=approval
            )
            await self._publications.add_bundle(bundle=bundle)
            await self._audit.append(
                record=AuditRecord(
                    id=AuditId(value=uuid4().hex),
                    project_id=model.scope.project_id,
                    model_id=model.scope.model_id,
                    action=AuditAction.PUBLISH,
                    outcome=AuditOutcome.SUCCEEDED,
                    actor=actor,
                    reason=reason,
                    recorded_at=bundle.published_at,
                    before=(
                        AuditResource(
                            resource_id=stored.id,
                            revision=None,
                            content_hash=Hashing.hash_bytes(content=prepared_bytes),
                        ),
                    ),
                    after=(
                        AuditResource(
                            resource_id=bundle.id, revision=None, content_hash=bundle.content_hash
                        ),
                        AuditResource(
                            resource_id=bundle.approval.id,
                            revision=None,
                            content_hash=Hashing.hash_bytes(
                                content=RecordCodec.encode(value=bundle.approval)
                            ),
                        ),
                    ),
                )
            )
            await self._operations.complete(
                invocation=invocation,
                lease=claim,
                outcome=OperationOutcome(
                    resource_kind="bundle",
                    resource_id=bundle.id.value,
                    resource_version=version,
                ),
            )
            if approval is not None:
                self._require_unexpired(approval)
            return bundle

    @staticmethod
    def _require_unexpired(approval: PublicationAuthorization) -> None:
        if approval.expires_at is not None and approval.expires_at <= datetime.now(tz=UTC):
            raise AuthorizationError

    def _authorize(
        self,
        *,
        publication: PreparedPublication,
        version: str,
        actor: str,
        reason: str,
        grant: PublicationAuthorization | None,
    ) -> DomainModelBundle:
        now = datetime.now(tz=UTC)
        candidate = publication.candidate
        receipt = prepared_release(publication)
        prepared = preparation_digest(receipt)
        approval = ReleaseApproval(
            version=version,
            preparation_hash=prepared,
            host_assertion=None
            if grant is None
            else HostAssertion(id=grant.id, revision=grant.revision, expires_at=grant.expires_at),
            id=ApprovalId(value=uuid4().hex),
            scope=publication.scope,
            publication_id=publication.id,
            candidate_id=candidate.id,
            candidate_hash=candidate.content_hash,
            validation_id=publication.validation.id,
            workspace_revision=candidate.workspace_revision,
            review_snapshot_version=candidate.review_snapshot_version,
            policy_fingerprint=publication.policy_fingerprint,
            actor=actor,
            reason=reason,
            approved_at=now,
        )
        bundle = DomainModelBundle(
            id=BundleId(value=uuid4().hex),
            scope=publication.scope,
            version=version,
            publication=receipt,
            approval=approval,
            published_at=now,
            preparation_hash=prepared,
            content_hash=prepared,
        )
        bundle = replace(bundle, content_hash=release_digest(bundle))
        require_valid_bundle(bundle=bundle)
        return bundle

    async def diff(
        self,
        *,
        model: ModelInfo,
        before: DomainModelBundle | Candidate | ModelVersion,
        after: DomainModelBundle | Candidate | ModelVersion,
    ) -> ChangeSet:
        """Resolve both exact stored inputs before performing an immutable comparison."""
        async with self._transaction.begin(read_only=True):
            later, after_pin = await self._resolve(scope=model.scope, value=after)
            if type(before) not in (DomainModelBundle, ModelVersion, Candidate):
                raise TypeError("Compare an exact bundle, model version or candidate")
            if before.scope == model.scope:
                earlier, before_pin = await self._resolve(scope=model.scope, value=before)
            else:
                expected = later.baseline
                if isinstance(before, Candidate) or expected is None:
                    raise ScopeMismatchError
                declared = before.model_version if isinstance(before, DomainModelBundle) else before
                if declared != expected:
                    raise ScopeMismatchError
                bundle = await self._registered(value=before)
                earlier, before_pin = restored_candidate(bundle), bundle.model_version
        return compare_candidates(
            before=earlier,
            before_pin=before_pin,
            after=later,
            after_pin=after_pin,
        )

    async def _registered(self, *, value: DomainModelBundle | ModelVersion) -> DomainModelBundle:
        if isinstance(value, DomainModelBundle):
            require_valid_bundle(bundle=value)
        bundle = await self._publications.bundle(scope=value.scope, version=value.version)
        if (bundle if isinstance(value, DomainModelBundle) else bundle.model_version) != value:
            raise StaleStateError(message="Reload the registered model version before comparison")
        return bundle

    async def _resolve(
        self,
        *,
        scope: ModelScope,
        value: DomainModelBundle | Candidate | ModelVersion,
    ) -> tuple[Candidate, SnapshotReference]:
        if type(value) not in (DomainModelBundle, ModelVersion, Candidate):
            raise TypeError("Compare an exact bundle, model version or candidate")
        if value.scope != scope:
            raise ScopeMismatchError
        if isinstance(value, Candidate):
            stored = (
                await self._compilation.get_candidate(scope=scope, candidate_id=value.id)
            ).candidate
            if stored != value:
                raise StaleStateError(message="Reload the exact candidate before comparison")
            return stored, PublicationService._pin(candidate=stored)
        bundle = await self._registered(value=value)
        return restored_candidate(bundle), bundle.model_version

    @staticmethod
    def _pin(*, candidate: Candidate) -> CandidatePin:
        """Capture the candidate's exact identity and digest for publication."""
        return CandidatePin(
            scope=candidate.scope,
            candidate_id=candidate.id,
            content_hash=candidate.content_hash,
        )

    @staticmethod
    def _ready_or_blocked(*, publication: PreparedPublication) -> PreparedPublication:
        """Return a ready preparation or raise with the stored blocking result."""
        if not publication.ready:
            raise PublicationBlockedError(publication=publication)
        return publication
