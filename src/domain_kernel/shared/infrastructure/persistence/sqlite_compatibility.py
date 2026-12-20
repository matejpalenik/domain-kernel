"""Identify the SQLite generation before using its tables or restoring any payload."""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, final

from sqlalchemy import Integer, String, column, insert, select, table
from sqlalchemy.exc import DBAPIError

from domain_kernel.diagnostics import DatabaseCompatibilityError, DatabaseInspection
from domain_kernel.shared.infrastructure.persistence.authorization import initialize_authority
from domain_kernel.shared.infrastructure.persistence.catalog_fields import (
    incompatible,
)
from domain_kernel.shared.infrastructure.persistence.schema_metadata import SchemaMetadata
from domain_kernel.shared.infrastructure.persistence.schema_row import SchemaRow
from domain_kernel.shared.infrastructure.persistence.schema_version import SQLITE_UPGRADE_TARGET
from domain_kernel.shared.infrastructure.persistence.stored_records import StoredRecords
from domain_kernel.shared.infrastructure.persistence.workspace_format import (
    APPLICATION_ID,
    FORMAT_TABLE,
    GENERATION,
    RECORD_VERSIONS,
    SQLITE_SCHEMA,
)
from domain_kernel.shared.infrastructure.persistence.workspace_links import WorkspaceLinks

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.ext.asyncio import AsyncConnection


_MAX_VERSION_LENGTH = 10


def _safe_version(*, value: object) -> str | None:
    if (
        isinstance(value, str)
        and value.isascii()
        and value.isdecimal()
        and len(value) <= _MAX_VERSION_LENGTH
    ):
        return value
    return None


def _generation(*, value: object) -> str | None:
    """Expose a recognized generation label without echoing arbitrary stored text."""
    if isinstance(value, str) and value.startswith("WS-") and _safe_version(value=value[3:]):
        return value
    return None


def uninitialized() -> DatabaseInspection:
    """Describe an empty location without granting permission to create it."""
    return DatabaseInspection(
        status="uninitialized",
        code="database_uninitialized",
        recovery_guidance="Use initialize_database() on the selected empty SQLite location.",
    )


def snapshot_required() -> DatabaseCompatibilityError:
    """Refuse inspection when SQLite might recover or create journal companions."""
    return DatabaseCompatibilityError(
        inspection=DatabaseInspection(
            status="unavailable",
            code="database_snapshot_required",
            recovery_guidance=(
                "Preserve the database and all journal files. Quiesce writers and "
                "inspect a consistent SQLite snapshot in rollback journal mode."
            ),
        )
    )


def unavailable(*, error: SQLAlchemyError | OSError) -> DatabaseCompatibilityError:
    """Distinguish transient SQLite contention from access or database damage.

    Raise the translated error from None to keep paths and SQL out of public tracebacks.
    """
    cause = error.orig if isinstance(error, DBAPIError) else error
    code = getattr(cause, "sqlite_errorcode", None)
    if code in (
        sqlite3.SQLITE_IOERR_LOCK,
        sqlite3.SQLITE_READONLY_RECOVERY,
        sqlite3.SQLITE_READONLY_ROLLBACK,
    ):
        return snapshot_required()
    if isinstance(code, int) and code & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        inspection = DatabaseInspection(
            status="unavailable",
            code="database_busy",
            recovery_guidance="The database is locked. Retry after the other operation finishes.",
        )
    elif isinstance(code, int) and code & 0xFF in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
        inspection = incompatible(reason="The selected file is damaged or incompatible.")
    else:
        inspection = DatabaseInspection(
            status="unavailable",
            code="database_access",
            recovery_guidance="Check access to the configured SQLite database and its directory.",
        )
    return DatabaseCompatibilityError(inspection=inspection)


@final
class SQLiteCompatibility:
    """Manage a single supported generation on the caller's connection."""

    @staticmethod
    async def create(*, connection: AsyncConnection, level: int = 0) -> None:
        """Create both the relational catalog and all format markers atomically."""
        await connection.run_sync(SchemaMetadata.workspace().create_all)
        await initialize_authority(connection=connection, level=level)
        _ = await connection.execute(insert(SchemaRow).values(id=1, version=SQLITE_SCHEMA))
        _ = await connection.exec_driver_sql(FORMAT_TABLE)
        _ = await connection.exec_driver_sql(
            "INSERT INTO dk_record_format(family, generation, version) VALUES (?, ?, ?)",
            [(name, GENERATION, version) for name, version in RECORD_VERSIONS],
        )
        _ = await connection.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")

    @staticmethod
    async def _check_families(*, connection: AsyncConnection) -> None:
        name_column = column("family", String)
        generation_column = column("generation", String)
        version_column = column("version", Integer)
        formats = table("dk_record_format", name_column, generation_column, version_column)
        rows = await connection.execute(
            select(name_column, generation_column, version_column)
            .select_from(formats)
            .order_by(name_column)
            .limit(len(RECORD_VERSIONS) + 1)
        )
        expected = dict(RECORD_VERSIONS)
        for name, generation, version in rows:
            if name not in expected:
                raise DatabaseCompatibilityError(
                    inspection=incompatible(
                        reason="An incompatible record family is present.",
                        schema=SQLITE_SCHEMA,
                    )
                )
            if (
                generation != GENERATION
                or type(version) is not int
                or expected.pop(name) != version
            ):
                raise DatabaseCompatibilityError(
                    inspection=incompatible(
                        reason="Incompatible generation or record family version.",
                        schema=SQLITE_SCHEMA,
                        family=name,
                        version=version if type(version) is int else None,
                        generation=_generation(value=generation),
                    )
                )
        if expected:
            raise DatabaseCompatibilityError(
                inspection=incompatible(
                    reason="The record catalog is incomplete.",
                    schema=SQLITE_SCHEMA,
                    family=next(iter(expected)),
                )
            )

    @staticmethod
    async def _check_size(*, connection: AsyncConnection, empty: bool) -> None:
        """Check the file against the locked page inventory, including undeclared tails."""
        # Only use these pragma tables once the catalog excludes shadowing objects.
        databases = table("pragma_database_list", column("file", String), column("name", String))
        location = (
            select(column("file", String))
            .select_from(databases)
            .where(column("name", String) == "main")
        )
        path = Path((await connection.execute(location)).scalar_one())
        try:
            size = (await asyncio.to_thread(path.stat)).st_size
        except OSError as error:
            raise unavailable(error=error) from None
        pages = (
            await connection.execute(
                select(column("page_count", Integer)).select_from(table("pragma_page_count"))
            )
        ).scalar_one()
        page_size = (
            await connection.execute(
                select(column("page_size", Integer)).select_from(table("pragma_page_size"))
            )
        ).scalar_one()
        # BEGIN IMMEDIATE can reserve page one in memory for a zero-byte file.
        if size != pages * page_size and not (empty and size == 0):
            raise DatabaseCompatibilityError(
                inspection=incompatible(reason="The SQLite file size differs from its pages.")
            )

    @staticmethod
    async def _check_empty(*, connection: AsyncConnection) -> None:
        """Never claim an empty catalog that bears another application's markers."""
        await SQLiteCompatibility._check_size(connection=connection, empty=True)
        if (
            (await connection.exec_driver_sql("PRAGMA integrity_check(1)")).scalar_one() != "ok"
            or (await connection.exec_driver_sql("PRAGMA application_id")).scalar_one() != 0
            or (await connection.exec_driver_sql("PRAGMA user_version")).scalar_one() != 0
            or (await connection.exec_driver_sql("PRAGMA schema_version")).scalar_one() != 0
            or (await connection.exec_driver_sql("SELECT 1 FROM sqlite_schema LIMIT 1")).first()
        ):
            raise DatabaseCompatibilityError(
                inspection=incompatible(reason="Existing SQLite metadata is incompatible.")
            )

    @staticmethod
    async def check(
        *,
        connection: AsyncConnection,
        catalog: Mapping[str, str],
        expected: Mapping[str, str],
        initialize: bool = False,
        level: int = 0,
    ) -> None:
        """Reject foreign and partial files before querying any application-defined object."""
        if not catalog:
            await SQLiteCompatibility._check_empty(connection=connection)
            if not initialize:
                raise DatabaseCompatibilityError(inspection=uninitialized())
            await SQLiteCompatibility.create(connection=connection, level=level)
            return
        # A foreign table can shadow a pragma table function. Read this header
        # through the native pragma before trusting any application object.
        marker = await connection.exec_driver_sql("PRAGMA application_id")
        legacy = catalog == expected
        if marker.scalar_one() != (0 if legacy else APPLICATION_ID):
            raise DatabaseCompatibilityError(
                inspection=incompatible(reason="The SQLite file marker is incompatible.")
            )
        # Future schemas may add tables. Report a readable revision only when
        # the version table itself still has its exact trusted definition.
        schema = None
        if catalog.get("dk_schema") == expected["dk_schema"]:
            rows = (
                await connection.execute(select(SchemaRow.id, SchemaRow.version).limit(2))
            ).all()
            if len(rows) == 1 and rows[0][0] == 1:
                schema = _safe_version(value=rows[0][1])
        if not legacy and catalog != {**expected, "dk_record_format": FORMAT_TABLE}:
            raise DatabaseCompatibilityError(
                inspection=incompatible(
                    reason="The selected file lacks a compatible Domain Kernel schema.",
                    schema=schema,
                )
            )
        if legacy and schema == SQLITE_UPGRADE_TARGET:
            # Only the exact prior catalog is eligible for the diagnostic pass.
            await StoredRecords.verify(connection=connection, schema=schema)
        if legacy or schema != SQLITE_SCHEMA:
            raise DatabaseCompatibilityError(
                inspection=incompatible(
                    reason="The file has an incompatible database schema version.",
                    schema=schema,
                )
            )
        await SQLiteCompatibility._check_size(connection=connection, empty=False)
        await SQLiteCompatibility._check_families(connection=connection)

    @staticmethod
    async def check_integrity(*, connection: AsyncConnection, exhaustive: bool) -> None:
        """Check referential integrity before writes. Reserve index checks for inspection."""
        check = "PRAGMA integrity_check(1)" if exhaustive else "PRAGMA quick_check(1)"
        if (await connection.exec_driver_sql(check)).scalar_one() != "ok" or (
            await connection.exec_driver_sql("SELECT 1 FROM pragma_foreign_key_check LIMIT 1")
        ).first() is not None:
            raise DatabaseCompatibilityError(
                inspection=incompatible(
                    reason="The database failed integrity checks.",
                    schema=SQLITE_SCHEMA,
                )
            )

    @staticmethod
    async def inspect(*, connection: AsyncConnection) -> DatabaseInspection:
        """Verify physical consistency and every record in a recognized snapshot."""
        await SQLiteCompatibility.check_integrity(connection=connection, exhaustive=True)
        await StoredRecords.verify(connection=connection, schema=SQLITE_SCHEMA)
        await WorkspaceLinks.verify(connection=connection)
        return DatabaseInspection(
            status="ready",
            code="database_ready",
            recovery_guidance="",
            generation=GENERATION,
            schema_version=SQLITE_SCHEMA,
            record_versions=RECORD_VERSIONS,
        )
