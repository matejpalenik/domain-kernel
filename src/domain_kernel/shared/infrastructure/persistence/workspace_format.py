"""The registered SQLite storage contract. Nested values belong to their record family."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.batched_draft import _BatchedDraft
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.modeling.application.compilation_ports import CompiledSnapshot
from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
from domain_kernel.modeling.domain.publications import PreparedPublication
from domain_kernel.modeling.domain.snapshots import (
    Candidate,
    DecisionRecord,
    ReviewSnapshot,
    ValidationReport,
)
from domain_kernel.reconciliation.domain.models import Alignment
from domain_kernel.reference_packs.api.packs import ReferencePack
from domain_kernel.review.domain.models import ReviewCase, ReviewReceipt
from domain_kernel.shared.domain.entities.artifact import Artifact
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.sources.application.manifests import SourceManifest
from domain_kernel.sources.domain.models import (
    Evidence,
    IngestedSource,
    OriginalWriteIntent,
    RetainedDocument,
    RetainedExcerpt,
    Source,
    SourceProfile,
    SourceRevision,
)
from domain_kernel.sources.domain.parsed import ParsedPayload
from domain_kernel.sources.domain.statements import StatementPayload

# DKWS identifies the file type. Only dk_schema owns the relational schema version.
APPLICATION_ID: Final = 0x444B5753
SQLITE_SCHEMA: Final = "16"
GENERATION: Final = "WS-1"
FORMAT_TABLE: Final = (
    "CREATE TABLE dk_record_format (family TEXT PRIMARY KEY NOT NULL, "
    "generation TEXT NOT NULL, version INTEGER NOT NULL CHECK (version > 0))"
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordFamily:
    """Bind one independently persisted payload to its closed set of root types."""

    name: str
    version: int
    table: str
    field: str
    identity: str
    roots: tuple[type[object], ...]
    related: str | None = None
    fingerprint: str | None = None
    peer: str | None = None


# The complete catalog is SchemaMetadata.workspace() plus FORMAT_TABLE. These bindings
# cover binary payloads, optional variants and the serialized audit text discriminator.
FAMILIES: Final = (
    RecordFamily(
        name="discovery_run",
        version=3,
        table="dk_discovery_run",
        field="content",
        identity="id",
        roots=(DiscoveryRun,),
    ),
    # Diagnose an invalid batch before checking the parent intent copied into its row.
    RecordFamily(
        name="extraction_result",
        peer="intent",
        version=2,
        table="dk_extraction",
        field="result",
        identity="identity",
        roots=(DiscoveryDraft, _BatchedDraft, _ProposalBatch),
    ),
    RecordFamily(
        name="extraction_intent",
        peer="result",
        version=2,
        table="dk_extraction",
        field="intent",
        identity="identity",
        roots=(ExtractionIntent,),
    ),
    RecordFamily(
        name="alignment",
        related="draft_id",
        version=1,
        table="dk_reconciliation",
        field="content",
        identity="id",
        roots=(Alignment,),
    ),
    RecordFamily(
        name="definition",
        version=2,
        table="dk_definition_revision",
        field="content",
        identity="identity",
        roots=(Definition,),
    ),
    RecordFamily(
        name="review_case",
        version=4,
        table="dk_review_case_version",
        field="content",
        identity="identity",
        roots=(ReviewCase,),
    ),
    RecordFamily(
        name="decision",
        related="case_id",
        version=4,
        table="dk_decision",
        field="content",
        identity="id",
        roots=(DecisionRecord,),
    ),
    RecordFamily(
        name="review_receipt",
        related="case_id",
        peer="content",
        version=2,
        table="dk_decision",
        field="receipt",
        identity="id",
        roots=(ReviewReceipt,),
    ),
    RecordFamily(
        name="candidate",
        version=4,
        table="dk_candidate",
        field="candidate",
        identity="id",
        roots=(Candidate,),
    ),
    RecordFamily(
        name="candidate_review",
        peer="candidate",
        version=4,
        table="dk_candidate",
        field="review",
        identity="id",
        roots=(ReviewSnapshot, CompiledSnapshot),
    ),
    RecordFamily(
        name="validation_report",
        related="candidate_id",
        version=2,
        table="dk_validation_report",
        field="report",
        identity="id",
        roots=(ValidationReport,),
    ),
    RecordFamily(
        name="publication",
        related="candidate_id",
        version=4,
        table="dk_publication",
        field="data",
        identity="id",
        roots=(PreparedPublication,),
    ),
    RecordFamily(
        name="bundle",
        related="publication_id",
        fingerprint="content_hash",
        version=4,
        table="dk_bundle",
        field="data",
        identity="id",
        roots=(DomainModelBundle,),
    ),
    RecordFamily(
        name="reference_pack",
        related="key",
        fingerprint="content_hash",
        version=1,
        table="dk_model_pack_selection",
        field="payload",
        identity="model_id",
        roots=(ReferencePack,),
    ),
    RecordFamily(
        name="source",
        related="name",
        version=1,
        table="dk_source",
        field="data",
        identity="identity",
        roots=(Source,),
    ),
    RecordFamily(
        name="source_revision",
        related="source_id",
        version=1,
        table="dk_source_revision",
        field="data",
        identity="revision_id",
        roots=(SourceRevision,),
    ),
    RecordFamily(
        name="source_ingestion",
        related="source_id",
        peer="profile_data",
        version=2,
        table="dk_source_ingestion",
        field="data",
        identity="revision_id",
        roots=(IngestedSource,),
    ),
    RecordFamily(
        name="source_profile",
        peer="data",
        related="source_id",
        version=1,
        table="dk_source_ingestion",
        field="profile_data",
        identity="revision_id",
        roots=(SourceProfile,),
    ),
    RecordFamily(
        name="source_manifest",
        version=1,
        table="dk_source_manifest",
        field="data",
        identity="identity",
        roots=(SourceManifest,),
    ),
    RecordFamily(
        name="copy_intent",
        version=2,
        table="dk_source_copy_intent",
        field="data",
        identity="identity",
        roots=(OriginalWriteIntent,),
    ),
    RecordFamily(
        name="evidence",
        version=1,
        table="dk_source_evidence",
        field="data",
        identity="identity",
        roots=(Evidence,),
    ),
    RecordFamily(
        name="excerpt",
        version=1,
        table="dk_source_excerpt",
        field="data",
        identity="identity",
        roots=(RetainedExcerpt,),
    ),
    RecordFamily(
        name="document",
        related="source_id",
        fingerprint="fingerprint",
        version=1,
        table="dk_source_document",
        field="data",
        identity="revision_id",
        roots=(RetainedDocument,),
    ),
    RecordFamily(
        name="parsed_payload",
        version=1,
        table="dk_source_parsed_payload",
        field="data",
        identity="revision_id",
        roots=(ParsedPayload, StatementPayload),
    ),
    RecordFamily(
        name="audit_artifact",
        related="store",
        fingerprint="content_hash",
        version=1,
        table="dk_audit_effect",
        field="identity",
        identity="event",
        roots=(Artifact,),
    ),
)
# These four roots are intentionally allowed only by their enclosing codec.
EXTRA_ROOTS: Final = frozenset({_BatchedDraft, _ProposalBatch, CompiledSnapshot, DomainModelBundle})
RECORD_VERSIONS: Final = tuple(sorted((family.name, family.version) for family in FAMILIES))
