"""Keep a read lock across SQLite's first access to a writable connection."""

from __future__ import annotations

import asyncio
import sqlite3
import stat
import time
from pathlib import Path
from typing import TYPE_CHECKING, final

from sqlalchemy import event
from sqlalchemy.engine import AdaptedConnection

from domain_kernel.diagnostics import DatabaseCompatibilityError
from domain_kernel.shared.infrastructure.persistence.catalog_fields import incompatible
from domain_kernel.shared.infrastructure.persistence.database_completion import DatabaseCompletion
from domain_kernel.shared.infrastructure.persistence.sqlite_compatibility import (
    snapshot_required,
    unavailable,
)

if TYPE_CHECKING:
    import aiosqlite
    from sqlalchemy.engine.interfaces import ExecutionContext
    from sqlalchemy.ext.asyncio import AsyncEngine


@final
class SQLiteEntry:
    """Check companion files without closing ordinary file descriptors over SQLite locks."""

    @staticmethod
    def exists(*, path: Path, timeout: float) -> bool:
        """Allow an active bootstrap to finish before refusing an orphan journal."""
        deadline = time.monotonic() + min(timeout, 0.25)
        journal = Path(str(path) + "-journal")
        while True:
            # SQLite creates the main file before the journal. Sample in reverse order.
            rollback = journal.exists()
            try:
                status = path.stat()
            except FileNotFoundError:
                status = None
            if status is not None and not stat.S_ISREG(status.st_mode):
                raise DatabaseCompatibilityError(
                    inspection=incompatible(reason="Select a compatible SQLite file.")
                )
            if path.is_symlink() and status is None:
                raise DatabaseCompatibilityError(
                    inspection=incompatible(reason="The configured link has no database target.")
                )
            if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm")):
                raise snapshot_required()
            if not rollback or (status is not None and status.st_size > 0):
                return status is not None
            if status is None or time.monotonic() >= deadline:
                raise snapshot_required()
            time.sleep(0.005)

    @staticmethod
    def _initializing(path: Path, /) -> bool:
        return Path(str(path) + "-journal").exists() and path.stat().st_size == 0

    @staticmethod
    def install(*, engine: AsyncEngine, path: Path, busy_timeout: float) -> None:
        """Protect the first database access on each operation connection."""

        @event.listens_for(engine.sync_engine, "do_execute")
        def guard_entry(
            _cursor: object, statement: str, _parameters: object, context: ExecutionContext
        ) -> bool:
            """Pin the snapshot at execution, after any pre-statement events."""
            if statement not in ("BEGIN", "BEGIN IMMEDIATE"):
                return False
            dbapi = context.root_connection.connection.dbapi_connection
            if not isinstance(dbapi, AdaptedConnection):
                raise TypeError("An asynchronous SQLite connection is required")

            async def begin(driver: object) -> None:
                await DatabaseCompletion.finish(
                    SQLiteEntry.begin(
                        driver=driver, path=path, busy_timeout=busy_timeout, statement=statement
                    )
                )

            dbapi.run_async(begin)
            return True

    @staticmethod
    async def begin(*, driver: object, path: Path, busy_timeout: float, statement: str) -> None:
        """Bridge a safe read snapshot to the actual SQLite transaction.

        A writable open can recover a hot journal on its very first page read.
        A second, read-only connection pins the file against journal mode changes
        until the operation owns its own SHARED or RESERVED lock. Never wait for
        a competing writer while holding a reader that could prevent its commit.
        """
        import aiosqlite  # noqa: PLC0415 - Do not select a SQLite driver for PostgreSQL.

        if not isinstance(driver, aiosqlite.Connection):
            raise TypeError("SQLite entry requires the configured aiosqlite driver")
        deadline = time.monotonic() + busy_timeout
        try:
            _ = await driver.execute_fetchall("PRAGMA busy_timeout = 0")
            while True:
                try:
                    acquired = await SQLiteEntry._acquire(
                        driver=driver,
                        path=path,
                        reader=aiosqlite.connect(
                            database=path.as_uri() + "?mode=ro",
                            uri=True,
                            timeout=0,
                            isolation_level=None,
                        ),
                        statement=statement,
                        busy_timeout=max(0.0, deadline - time.monotonic()),
                    )
                    if acquired:
                        break
                    if time.monotonic() >= deadline:
                        raise snapshot_required()
                except sqlite3.OperationalError as error:
                    if (
                        error.sqlite_errorcode != sqlite3.SQLITE_BUSY
                        or time.monotonic() >= deadline
                    ):
                        raise
                    if driver.in_transaction:
                        await driver.rollback()
                await asyncio.sleep(0.005)
            _ = await driver.execute_fetchall(f"PRAGMA busy_timeout = {int(1000 * busy_timeout)}")
        except OSError as error:
            raise unavailable(error=error) from None

    @staticmethod
    async def _acquire(
        *,
        driver: aiosqlite.Connection,
        reader: aiosqlite.Connection,
        path: Path,
        statement: str,
        busy_timeout: float,
    ) -> bool:
        _ = await asyncio.to_thread(SQLiteEntry.exists, path=path, timeout=busy_timeout)
        async with reader:
            _ = await reader.execute_fetchall("PRAGMA trusted_schema = OFF")
            _ = await reader.execute_fetchall("PRAGMA locking_mode = EXCLUSIVE")
            _ = await reader.execute_fetchall("BEGIN")
            _ = await reader.execute_fetchall("PRAGMA schema_version")
            modes = await reader.execute_fetchall("PRAGMA journal_mode")
            if next(iter(modes))[0] == "wal":
                raise snapshot_required()
            # The first stat may have raced a writer. Do not wait while holding SHARED.
            if await asyncio.to_thread(SQLiteEntry._initializing, path):
                return False
            _ = await driver.execute_fetchall(statement)
            if statement == "BEGIN":
                # Deferred BEGIN alone does not acquire a shared lock.
                _ = await driver.execute_fetchall("PRAGMA schema_version")
            return True
