"""Validate exact persisted formats and turn data failures into safe SDK diagnostics."""

from __future__ import annotations

import hashlib
import re
from functools import cache
from typing import TYPE_CHECKING, Final, final

from sqlalchemy import LargeBinary, String, column, literal, select, union_all

from domain_kernel.diagnostics import DatabaseCompatibilityError, DatabaseInspection
from domain_kernel.reference_packs.api.packs import ReferencePack
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.artifact import Artifact
from domain_kernel.shared.domain.types.audit_resource_id import AUDIT_RESOURCE_TYPES
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.infrastructure.persistence.batch_inventory import (
    BatchInventory,
    BatchPart,
)
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.rows.audit_row import AuditRow
from domain_kernel.shared.infrastructure.persistence.rows.effect_row import EffectRow
from domain_kernel.shared.infrastructure.persistence.schema_metadata import SchemaMetadata
from domain_kernel.shared.infrastructure.persistence.workspace_format import (
    EXTRA_ROOTS,
    FAMILIES,
    GENERATION,
    RECORD_VERSIONS,
    SQLITE_SCHEMA,
    RecordFamily,
)
from domain_kernel.sources.application.manifests import SourceManifest
from domain_kernel.sources.infrastructure.rows.ingestion_row import _IngestionRow

if TYPE_CHECKING:
    from sqlalchemy import Select
    from sqlalchemy.ext.asyncio import AsyncConnection

_DATA_ERRORS: Final = (
    AttributeError,
    ValueError,
    TypeError,
    LookupError,
    ArithmeticError,
    RecursionError,
    DomainKernelError,
)
_RECOVERY: Final = (
    "Preserve the incompatible database. Use the matching SDK on a private copy to "
    "inspect or export the original records."
)


def _record_id(*, identifier: object, content: bytes) -> str:
    """Expose SDK-generated identifiers only. Never return arbitrary stored text."""
    if isinstance(identifier, str) and re.fullmatch(r"[a-f0-9]{32}", identifier):
        return identifier
    return "sha256:" + hashlib.sha256(content).hexdigest()


def invalid_record(
    *,
    family: RecordFamily,
    identifier: object,
    content: bytes,
    schema: str | None = None,
) -> DatabaseCompatibilityError:
    """Report the safe identity and only those format versions that are known."""
    current = schema == SQLITE_SCHEMA
    return DatabaseCompatibilityError(
        inspection=DatabaseInspection(
            status="incompatible",
            code="database_record",
            recovery_guidance=_RECOVERY,
            schema_version=schema,
            generation=GENERATION if current else None,
            record_versions=RECORD_VERSIONS if current else (),
            record_family=family.name,
            record_version=family.version if current else None,
            codec_version=(
                None
                if family.name in ("source_manifest", "reference_pack")
                else RecordCodec.envelope_version(content=content)
            ),
            record_id=_record_id(identifier=identifier, content=content),
        )
    )


def _payload(
    *, family: RecordFamily, value: object, identifier: object, schema: str | None
) -> bytes:
    """Check SQLite storage classes before entering a typed decoder."""
    if family.name == "audit_artifact":
        if isinstance(value, str):
            return value.encode()
    elif isinstance(value, bytes):
        return value
    raise invalid_record(family=family, identifier=identifier, content=b"", schema=schema)


_BY_TYPE: Final = {root: family for family in FAMILIES for root in family.roots}
_CACHE_LIMIT: Final = 4096
_EFFECT_GROUPS: Final = ("intent", "before", "after")
_ARTIFACT_TAGS: Final = ("artifact", "artifact-record")
_RECORD_PREFIX: Final = '{"record":'
_RESOURCE_TAGS: Final = frozenset(kind.__name__ for kind in AUDIT_RESOURCE_TYPES)


@final
class VerifiedPayloads:
    """Remember successful decodes for one client, never a database-wide verdict."""

    def __init__(self) -> None:
        """Keep only digests, independently of the size of the stored bytes."""
        self._seen: dict[tuple[str, int, bytes, str | None], BatchPart | None] = {}

    def validate(
        self,
        *,
        family: RecordFamily,
        content: bytes,
        row_key: RecordKey | None = None,
    ) -> BatchPart | None:
        """Hash the current bytes and any row binding before reusing a codec result."""
        key = (
            family.name,
            family.version,
            hashlib.sha256(content).digest(),
            row_key.digest() if row_key is not None else None,
        )
        if key in self._seen:
            return self._seen[key]
        part = StoredRecords.validate(family=family, content=content, row_key=row_key)
        if len(self._seen) < _CACHE_LIMIT:
            self._seen[key] = part
        return part


@final
class StoredRecords:
    """Read registered roots without widening RecordCodec's nested allowlist."""

    @staticmethod
    def mismatch(
        *, expected: type[object], identifier: object, content: bytes = b""
    ) -> DatabaseCompatibilityError:
        """Report an inconsistent selector without exposing its stored value."""
        return invalid_record(family=_BY_TYPE[expected], identifier=identifier, content=content)

    @staticmethod
    def check_effect(*, row: EffectRow) -> None:
        """A changed tag must not hide an artifact from the registered reader."""
        if row.group in _EFFECT_GROUPS and (row.group != "intent" or row.position == 0):
            if row.kind in _ARTIFACT_TAGS and row.revision is None and row.store is not None:
                if row.kind == "artifact-record" or (
                    type(row.identity) is str and not row.identity.startswith(_RECORD_PREFIX)
                ):
                    return
            elif (
                row.kind in _RESOURCE_TAGS
                and row.group != "intent"
                and row.store is None
                and row.provider_version is None
            ):
                return
        raise invalid_record(family=_BY_TYPE[Artifact], identifier=row.event, content=b"")

    @staticmethod
    def decode[T](
        *,
        content: bytes | str,
        expected: type[T],
        identifier: str | int | None = None,
        key: RecordKey | None = None,
    ) -> T:
        """Translate failures at the persistence boundary, outside the domain codec."""
        family = _BY_TYPE[expected]
        if key is not None:
            identifier = key.identifier
        data = _payload(family=family, value=content, identifier=identifier, schema=None)
        try:
            value = RecordCodec.decode(
                content=data,
                expected=expected,
                root_type=expected if expected in EXTRA_ROOTS else None,
            )
            if key is not None and not key.matches(value=value):
                raise ValueError("The record does not match the selected row")
        except _DATA_ERRORS:
            raise invalid_record(family=family, identifier=identifier, content=data) from None
        return value

    @staticmethod
    def pack(*, content: bytes, key: RecordKey) -> ReferencePack:
        """Restore a materialized selection with its own closed codec."""
        family = _BY_TYPE[ReferencePack]
        identifier = key.identifier
        data = _payload(family=family, value=content, identifier=identifier, schema=None)
        try:
            pack = ReferencePack.deserialize(payload=data)
            if not key.matches(value=pack):
                raise ValueError("The materialized selection differs from its stored pin")
        except _DATA_ERRORS:
            raise invalid_record(family=family, identifier=identifier, content=data) from None
        return pack

    @staticmethod
    def manifest(*, content: bytes, key: RecordKey) -> bytes:
        """Verify a source manifest before passing its bytes to the application."""
        family = _BY_TYPE[SourceManifest]
        identifier = key.identifier
        data = _payload(family=family, value=content, identifier=identifier, schema=None)
        try:
            _ = StoredRecords.validate(family=family, content=data, row_key=key)
        except _DATA_ERRORS:
            raise invalid_record(family=family, identifier=identifier, content=data) from None
        return data

    @staticmethod
    def validate(
        *,
        family: RecordFamily,
        content: bytes,
        row_key: RecordKey | None = None,
    ) -> BatchPart | None:
        """Respect the distinct existing pack, manifest and SDK record codecs."""
        value = StoredRecords._restore(family=family, content=content)
        if row_key is not None and not row_key.matches(value=value):
            raise ValueError("The payload does not belong to this database row")
        return BatchPart.capture(value=value, intent=None if row_key is None else row_key.peer)

    @staticmethod
    def _restore(*, family: RecordFamily, content: bytes) -> object:
        if family.roots == (ReferencePack,):
            return ReferencePack.deserialize(payload=content)
        if family.roots == (SourceManifest,):
            manifest = SourceManifest.model_validate_json(content)
            if manifest.model_dump_json().encode() != content:
                raise ValueError("The manifest differs from its stored representation")
            return manifest
        for expected in family.roots:
            try:
                return RecordCodec.decode(
                    content=content,
                    expected=expected,
                    root_type=expected if expected in EXTRA_ROOTS else None,
                )
            except ValueError:
                if expected is family.roots[-1]:
                    raise
        raise RuntimeError("The record family has no registered roots")

    @staticmethod
    @cache
    def _selection(
        *, family: RecordFamily
    ) -> Select[str, str, bytes, str, str, str, str, str, bytes, bytes]:
        """Stream raw SQLite values. SQL type annotations must never coerce stored types."""
        table = SchemaMetadata.workspace().tables[family.table]
        data = column(family.field, LargeBinary)
        if family.name == "audit_artifact":
            return (
                select(
                    literal(family.name),
                    column("event", String),
                    data,
                    AuditRow.project_id,
                    column("model_id", String),
                    column("provider_version", String),
                    column("store", String),
                    column("content_hash", String),
                    literal(None, LargeBinary),
                    literal(None, LargeBinary),
                )
                .select_from(EffectRow)
                .join(AuditRow, EffectRow.event == AuditRow.number)
                .where(EffectRow.kind == "artifact-record")
            )
        version = "revision" if family.name == "definition" else "version"
        return (
            select(
                literal(family.name),
                column(family.identity, String),
                data,
                column("project_id", String),
                column("model_id", String) if "model_id" in table.c else literal(None, String),
                column(version, String) if version in table.c else literal(None, String),
                column(family.related, String) if family.related else literal(None, String),
                column(family.fingerprint, String) if family.fingerprint else literal(None, String),
                column(family.peer, LargeBinary) if family.peer else literal(None, LargeBinary),
                _IngestionRow.registered_revision()
                if family.name == "source_ingestion"
                else literal(None, LargeBinary),
            )
            .select_from(table)
            .where(data.is_not(None))
        )

    @staticmethod
    async def verify(
        *, connection: AsyncConnection, schema: str, verified: VerifiedPayloads | None = None
    ) -> None:
        """Stream a single transaction snapshot in bounded batches."""
        families = {family.name: family for family in FAMILIES}
        inventory: dict[bytes, BatchInventory] = {}
        # Include unknown tags and records moved into another effect class.
        bad_effect = (
            await connection.execute(
                select(EffectRow.event)
                .where(
                    EffectRow.group.not_in(_EFFECT_GROUPS)
                    | (
                        (EffectRow.group == "intent")
                        & ((EffectRow.position != 0) | EffectRow.kind.not_in(_ARTIFACT_TAGS))
                    )
                    | EffectRow.kind.not_in(_RESOURCE_TAGS.union(_ARTIFACT_TAGS))
                    | (
                        EffectRow.kind.in_(_ARTIFACT_TAGS)
                        & (EffectRow.revision.is_not(None) | EffectRow.store.is_(None))
                    )
                    | (
                        EffectRow.kind.in_(_RESOURCE_TAGS)
                        & (EffectRow.store.is_not(None) | EffectRow.provider_version.is_not(None))
                    )
                    | (
                        (EffectRow.kind == "artifact")
                        & (EffectRow.identity.bool_op("GLOB")(_RECORD_PREFIX + "*"))
                    )
                )
                .limit(1)
            )
        ).first()
        if bad_effect is not None:
            raise invalid_record(
                family=_BY_TYPE[Artifact], identifier=bad_effect[0], content=b"", schema=schema
            )
        statement = union_all(*(StoredRecords._selection(family=item) for item in FAMILIES))
        validate = StoredRecords.validate if verified is None else verified.validate
        # A rejected batch must release the cursor even when the caller retains the error.
        result = await connection.stream(statement)
        try:
            async for (
                name,
                identifier,
                payload,
                project,
                model,
                version,
                related,
                fingerprint,
                peer,
                revision_data,
            ) in result.yield_per(8):
                family = families[name]
                content = _payload(
                    family=family, value=payload, identifier=identifier, schema=schema
                )
                row_key = RecordKey(
                    project_id=project,
                    model_id=model,
                    identifier=identifier,
                    version=version,
                    related_id=related,
                    fingerprint=fingerprint,
                    peer=peer,
                    revision_data=revision_data,
                )
                try:
                    part = validate(family=family, content=content, row_key=row_key)
                except _DATA_ERRORS:
                    raise invalid_record(
                        family=family, identifier=identifier, content=content, schema=schema
                    ) from None
                if part is not None:
                    failure = invalid_record(
                        family=family, identifier=identifier, content=content, schema=schema
                    )
                    group = inventory.setdefault(part.intent, BatchInventory(failure=failure))
                    group.add(part=part, failure=failure)
        finally:
            await result.close()
        for group in inventory.values():
            group.check()
