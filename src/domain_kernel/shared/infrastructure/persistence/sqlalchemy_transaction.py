from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, final, override

from sqlalchemy.exc import DBAPIError

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.discovery.application.protocols.discovery_transaction import DiscoveryTransaction
from domain_kernel.discovery.infrastructure.persistence.repositories import (
    sqlalchemy_discovery_runs,
)
from domain_kernel.discovery.infrastructure.persistence.repositories.sqlalchemy_extraction import (
    SqlAlchemyExtraction,
)
from domain_kernel.modeling.application.dependencies import (
    DependencyTransaction,
    PublishedDependencies,
)
from domain_kernel.modeling.application.publication_ports import PublicationTransaction
from domain_kernel.modeling.infrastructure.sqlite_compilation import SQLiteCompilation
from domain_kernel.modeling.infrastructure.sqlite_dependencies import SQLiteDependencyPins
from domain_kernel.modeling.infrastructure.sqlite_publications import SQLitePublications
from domain_kernel.reconciliation.application.ports import ReconciliationTransaction
from domain_kernel.reconciliation.infrastructure.sqlite_reconciliation import SQLiteReconciliation
from domain_kernel.reference_packs.infrastructure.sqlite_selection import SQLiteSelectedPacks
from domain_kernel.review.infrastructure.sqlite_review import SQLiteDefinitions, SQLiteReviews
from domain_kernel.shared.infrastructure.persistence.authorization import LocalAuthority
from domain_kernel.shared.infrastructure.persistence.sqlite_compatibility import unavailable
from domain_kernel.shared.infrastructure.persistence.workspace_format import (
    GENERATION,
    RECORD_VERSIONS,
    SQLITE_SCHEMA,
)
from domain_kernel.shared.infrastructure.sqlite_database import SQLiteDatabase
from domain_kernel.sources.application.ports import SourceTransaction
from domain_kernel.sources.infrastructure.sqlite_sources import SQLiteSources

from .repositories.sqlalchemy_audit_repository import (
    SqlAlchemyAuditRepository,
)
from .repositories.sqlalchemy_idempotency_repository import (
    SqlAlchemyIdempotencyRepository,
)
from .repositories.sqlalchemy_model_catalog import (
    SqlAlchemyModelCatalog,
)
from .repositories.sqlalchemy_project_catalog import (
    SqlAlchemyProjectCatalog,
)
from .repositories.sqlalchemy_workspace_revisions import (
    SqlAlchemyWorkspaceRevisions,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from sqlalchemy.ext.asyncio import AsyncSession

    from domain_kernel.discovery.application.protocols.discovery_runs import DiscoveryRuns
    from domain_kernel.discovery.application.protocols.extraction_repository import (
        ExtractionRepository,
    )
    from domain_kernel.modeling.application.compilation_ports import CompilationRepository
    from domain_kernel.modeling.application.protocols.model_catalog import ModelCatalog
    from domain_kernel.modeling.application.publication_ports import PublicationRepository
    from domain_kernel.projects.application.protocols.project_catalog import ProjectCatalog
    from domain_kernel.reconciliation.application.ports import ReconciliationRepository
    from domain_kernel.reference_packs.application.selection_ports import SelectedPacks
    from domain_kernel.review.application.ports import DefinitionRepository, ReviewRepository
    from domain_kernel.shared.application.idempotency.clock import Clock
    from domain_kernel.shared.application.protocols.audit_repository import AuditRepository
    from domain_kernel.shared.application.protocols.idempotency_repository import (
        IdempotencyRepository,
    )
    from domain_kernel.shared.application.protocols.workspace_revisions import WorkspaceRevisions
    from domain_kernel.shared.infrastructure.persistence.stored_records import VerifiedPayloads
    from domain_kernel.sources.application.ports import SourceRepository

from domain_kernel.shared.infrastructure.persistence.database_completion import DatabaseCompletion


@final
class SqlAlchemyTransaction(
    PublicationTransaction,
    DependencyTransaction,
    SourceTransaction,
    ReconciliationTransaction,
    DiscoveryTransaction,
):
    """Transaction manager backed by one session acquired for the operation."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        clock: Clock,
        level: int = 0,
        verified: VerifiedPayloads | None = None,
    ) -> None:
        """Bind the operation's clean session."""
        self._session = session
        self._authority = LocalAuthority(session=session, level=level)
        self._verified = verified
        self._operations = SqlAlchemyIdempotencyRepository(session=session, clock=clock)
        self._audit = SqlAlchemyAuditRepository(session=session)
        self._revisions = SqlAlchemyWorkspaceRevisions(session=session)

        self._projects = SqlAlchemyProjectCatalog(session=session)
        self._models = SqlAlchemyModelCatalog(session=session)

        self._definitions = SQLiteDefinitions(session=session)
        self._reviews = SQLiteReviews(session=session)
        self._compilation = SQLiteCompilation(session=session)
        self._publications = SQLitePublications(session=session)
        self._packs = SQLiteSelectedPacks(session=session)

        self._sources = SQLiteSources(session=session)

        self._extraction = SqlAlchemyExtraction(session=session)
        self._discovery_runs = sqlalchemy_discovery_runs.SqlAlchemyDiscoveryRuns(session=session)
        self._reconciliation = SQLiteReconciliation(session=session)

        self._dependencies = PublishedDependencies(
            pins=SQLiteDependencyPins(session=session),
            releases=self._publications,
        )

    @property
    @override
    def audit(self) -> AuditRepository:
        """The audit repository bound to the operation's session."""
        return self._audit

    @property
    @override
    def revisions(self) -> WorkspaceRevisions:
        """The workspace revision repository bound to this session."""
        return self._revisions

    @property
    @override
    def projects(self) -> ProjectCatalog:
        """The project catalog bound to this session."""
        return self._projects

    @property
    @override
    def models(self) -> ModelCatalog:
        """The model catalog bound to this session."""
        return self._models

    @property
    @override
    def definitions(self) -> DefinitionRepository:
        """The authored definition repository bound to this session."""
        return self._definitions

    @property
    @override
    def compilation(self) -> CompilationRepository:
        """The compilation repository bound to this session."""
        return self._compilation

    @property
    @override
    def packs(self) -> SelectedPacks:
        """The reference-pack selection repository bound to this session."""
        return self._packs

    @property
    @override
    def dependencies(self) -> PublishedDependencies:
        """The session-bound resolver for pinned model dependencies."""
        return self._dependencies

    @property
    @override
    def authority(self) -> LocalAuthority:
        """Provide the authorization state observed in this transaction."""
        return self._authority

    @property
    @override
    def publications(self) -> PublicationRepository:
        """The publication repository bound to this session."""
        return self._publications

    @property
    @override
    def sources(self) -> SourceRepository:
        """The source and evidence repository bound to this session."""
        return self._sources

    @property
    @override
    def extraction(self) -> ExtractionRepository:
        """The extraction repository bound to this session."""
        return self._extraction

    @property
    @override
    def discovery_runs(self) -> DiscoveryRuns:
        """The discovery run repository bound to this session."""
        return self._discovery_runs

    @property
    @override
    def reconciliation(self) -> ReconciliationRepository:
        """The reconciliation repository bound to this session."""
        return self._reconciliation

    @property
    @override
    def reviews(self) -> ReviewRepository:
        """The review case repository bound to this session."""
        return self._reviews

    @property
    @override
    def operations(self) -> IdempotencyRepository:
        """The idempotency repository bound to this session."""
        return self._operations

    @override
    @asynccontextmanager
    async def begin(self, *, read_only: bool = False) -> AsyncGenerator[None]:
        """Open a transaction and commit or roll back before releasing ownership."""
        if self._session.in_transaction():
            raise RuntimeError("The database transaction is already active")

        _ = await self._session.begin()

        try:
            dialect = self._session.get_bind().dialect.name
            sqlite = dialect == "sqlite"
            if sqlite:
                await SQLiteDatabase.guard(
                    session=self._session, read_only=read_only, verified=self._verified
                )
            elif dialect == "postgresql" and not read_only:
                # A writer waiting for the model lock must see the winning transaction
                # in its subsequent predecessor query, even with stricter server defaults.
                _ = await self._session.connection(
                    execution_options={"isolation_level": "READ COMMITTED"}
                )
            elif read_only and dialect == "postgresql":
                # A decision, its event and its receipt must come from the same commit
                # snapshot even if a writer commits between the repository queries.
                _ = await self._session.connection(
                    execution_options={"isolation_level": "REPEATABLE READ"}
                )
            await self._authority.guard(read_only=read_only)
            try:
                yield
            except DatabaseCompatibilityError as error:
                # The shared repositories also serve PostgreSQL. Only an actual
                # SQLite transaction can attest the file generation on a failed read.
                report = error.inspection
                if not sqlite or report.record_family is None or report.schema_version is not None:
                    raise
                raise DatabaseCompatibilityError(
                    inspection=replace(
                        report,
                        schema_version=SQLITE_SCHEMA,
                        generation=GENERATION,
                        record_version=dict(RECORD_VERSIONS).get(report.record_family),
                        record_versions=RECORD_VERSIONS,
                    )
                ) from None
            try:
                await DatabaseCompletion.finish(self._session.commit())
            except DBAPIError as error:
                # SQLITE_BUSY at COMMIT leaves the transaction uncommitted.
                # Only expose a retry once cleanup below has succeeded.
                if sqlite and (failure := unavailable(error=error)).retryable:
                    raise failure from None
                raise
        except BaseException:
            await DatabaseCompletion.finish(self._session.rollback())
            raise
