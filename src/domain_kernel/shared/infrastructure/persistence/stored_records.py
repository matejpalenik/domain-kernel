"""Validate exact persisted formats and turn data failures into safe SDK diagnostics."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Final, final

from sqlalchemy import Integer, LargeBinary, String, column, literal, select, union_all

from domain_kernel.diagnostics import DatabaseCompatibilityError, DatabaseInspection
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.reference_packs.api.packs import ReferencePack
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.shared.hashing import Hashing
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


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryRunKey:
    """The row coordinates and optimistic version of a discovery checkpoint."""

    project_id: str
    model_id: str
    identifier: str
    version: int

    def restore(self, *, content: bytes) -> DiscoveryRun:
        """Require the embedded checkpoint to belong to this exact row."""
        run = StoredRecords.decode(
            content=content, expected=DiscoveryRun, identifier=self.identifier
        )
        snapshot = run.snapshot
        if (
            snapshot.scope.project_id.value != self.project_id
            or snapshot.scope.model_id.value != self.model_id
            or snapshot.id.value != self.identifier
            or type(self.version) is not int
            or snapshot.version != self.version
        ):
            raise invalid_record(
                family=_BY_TYPE[DiscoveryRun], identifier=self.identifier, content=content
            )
        return run

    def digest(self) -> str:
        """Bind cached verification to the row without retaining arbitrary stored text."""
        return Hashing.hash_json(
            value=(self.project_id, self.model_id, self.identifier, self.version)
        ).value


@final
class VerifiedPayloads:
    """Remember successful decodes for one client, never a database-wide verdict."""

    def __init__(self) -> None:
        """Keep only digests, independently of the size of the stored bytes."""
        self._seen: set[tuple[str, int, bytes, str | None]] = set()

    def validate(
        self, *, family: RecordFamily, content: bytes, run_key: DiscoveryRunKey | None = None
    ) -> None:
        """Hash the current bytes and any row binding before reusing a codec result."""
        key = (
            family.name,
            family.version,
            hashlib.sha256(content).digest(),
            run_key.digest() if run_key is not None else None,
        )
        if key in self._seen:
            return
        StoredRecords.validate(family=family, content=content, run_key=run_key)
        if len(self._seen) < _CACHE_LIMIT:
            self._seen.add(key)


@final
class StoredRecords:
    """Read registered roots without widening RecordCodec's nested allowlist."""

    @staticmethod
    def decode[T](
        *,
        content: bytes | str,
        expected: type[T],
        identifier: str | int | None = None,
    ) -> T:
        """Translate failures at the persistence boundary, outside the domain codec."""
        family = _BY_TYPE[expected]
        data = _payload(family=family, value=content, identifier=identifier, schema=None)
        try:
            return RecordCodec.decode(
                content=data,
                expected=expected,
                root_type=expected if expected in EXTRA_ROOTS else None,
            )
        except _DATA_ERRORS:
            raise invalid_record(family=family, identifier=identifier, content=data) from None

    @staticmethod
    def pack(*, content: bytes, identifier: str) -> ReferencePack:
        """Restore a materialized selection with its own closed codec."""
        family = _BY_TYPE[ReferencePack]
        data = _payload(family=family, value=content, identifier=identifier, schema=None)
        try:
            return ReferencePack.deserialize(payload=data)
        except _DATA_ERRORS:
            raise invalid_record(family=family, identifier=identifier, content=data) from None

    @staticmethod
    def manifest(*, content: bytes, identifier: str | None = None) -> bytes:
        """Verify a source manifest before passing its bytes to the application."""
        family = _BY_TYPE[SourceManifest]
        data = _payload(family=family, value=content, identifier=identifier, schema=None)
        try:
            StoredRecords.validate(family=family, content=data)
        except _DATA_ERRORS:
            raise invalid_record(family=family, identifier=identifier, content=data) from None
        return data

    @staticmethod
    def validate(
        *, family: RecordFamily, content: bytes, run_key: DiscoveryRunKey | None = None
    ) -> None:
        """Respect the distinct existing pack, manifest and SDK record codecs."""
        if family.roots == (DiscoveryRun,) and run_key is not None:
            _ = run_key.restore(content=content)
            return
        if family.roots == (ReferencePack,):
            _ = ReferencePack.deserialize(payload=content)
            return
        if family.roots == (SourceManifest,):
            manifest = SourceManifest.model_validate_json(content)
            if manifest.model_dump_json().encode() != content:
                raise ValueError("The manifest differs from its stored representation")
            return
        for expected in family.roots:
            try:
                _ = RecordCodec.decode(
                    content=content,
                    expected=expected,
                    root_type=expected if expected in EXTRA_ROOTS else None,
                )
            except ValueError:
                if expected is family.roots[-1]:
                    raise
            else:
                return

    @staticmethod
    @cache
    def _selection(*, family: RecordFamily) -> Select[str, str, bytes, str, str, int]:
        """Construct SQL from reviewed bindings only. Ignore absent optional payloads."""
        table = SchemaMetadata.workspace().tables[family.table]
        data = column(family.field, LargeBinary)
        run = family.roots == (DiscoveryRun,)
        query = (
            select(
                literal(family.name),
                column(family.identity, String),
                data,
                column("project_id", String) if run else literal(None, String),
                column("model_id", String) if run else literal(None, String),
                column("version", Integer) if run else literal(None, Integer),
            )
            .select_from(table)
            .where(data.is_not(None))
        )
        if family.name == "audit_artifact":
            query = query.where(column("kind", String) == "artifact-record")
        return query

    @staticmethod
    async def verify(
        *, connection: AsyncConnection, schema: str, verified: VerifiedPayloads | None = None
    ) -> None:
        """Stream a single transaction snapshot in bounded batches."""
        families = {family.name: family for family in FAMILIES}
        statement = union_all(*(StoredRecords._selection(family=item) for item in FAMILIES))
        validate = StoredRecords.validate if verified is None else verified.validate
        async with connection.stream(statement) as result:
            async for name, identifier, payload, project, model, version in result.yield_per(8):
                family = families[name]
                content = _payload(
                    family=family, value=payload, identifier=identifier, schema=schema
                )
                run_key = None
                if family.roots == (DiscoveryRun,):
                    run_key = DiscoveryRunKey(
                        project_id=project, model_id=model, identifier=identifier, version=version
                    )
                try:
                    validate(family=family, content=content, run_key=run_key)
                except _DATA_ERRORS:
                    raise invalid_record(
                        family=family, identifier=identifier, content=content, schema=schema
                    ) from None
