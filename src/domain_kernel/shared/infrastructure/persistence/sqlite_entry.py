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
    from sqlalchemy.engine.interfaces import DBAPIConnection, ExecutionContext
    from sqlalchemy.ext.asyncio import AsyncEngine
    from sqlalchemy.pool import ConnectionPoolEntry

_SQLITE_HEADER_SIZE = 100


def _text(content: bytes, /) -> str:
    """Never include invalid UTF-8 bytes from persisted text in a driver exception."""
    try:
        return content.decode()
    except UnicodeDecodeError:
        raise DatabaseCompatibilityError(
            inspection=incompatible(reason="The database contains invalid text.")
        ) from None


@final
class SQLiteEntry:
    """Check companion files without closing ordinary file descriptors over SQLite locks."""

    @staticmethod
    def _companions(path: Path, /) -> bool:
        """Check the selected name and SQLite's resolved filename without following sidecars."""
        target = path.resolve() if path.is_symlink() else path
        rollback = False
        for location in {path, target}:
            for suffix in ("-wal", "-shm", "-journal"):
                companion = Path(str(location) + suffix)
                try:
                    entry = companion.lstat()
                    if location != target or suffix != "-journal":
                        raise snapshot_required()
                    # A concurrent commit can unlink the journal during lstat.
                    # Recheck the name and apply every guard to any replacement.
                    if stat.S_ISREG(entry.st_mode) and entry.st_nlink == 0:
                        entry = companion.lstat()
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
                    raise snapshot_required()
                rollback = True
        return rollback

    @staticmethod
    def _sample(path: Path, /) -> tuple[bool, bool]:
        """Report file presence and whether an initializer may still be writing."""
        rollback = SQLiteEntry._companions(path)
        try:
            status = path.stat()
        except FileNotFoundError:
            if rollback:
                raise snapshot_required() from None
            if path.is_symlink():
                raise DatabaseCompatibilityError(
                    inspection=incompatible(reason="The configured link has no database target.")
                ) from None
            return False, False
        if not stat.S_ISREG(status.st_mode):
            raise DatabaseCompatibilityError(
                inspection=incompatible(reason="Select a compatible SQLite file.")
            )
        # With multiple hard links there is no way to locate every possible journal.
        if status.st_nlink > 1:
            raise snapshot_required()
        if 0 < status.st_size < _SQLITE_HEADER_SIZE:
            if rollback:
                raise snapshot_required()
            raise DatabaseCompatibilityError(
                inspection=incompatible(
                    reason="The SQLite file header is incomplete or incompatible."
                )
            )
        return True, rollback and status.st_size == 0

    @staticmethod
    def exists(*, path: Path, timeout: float) -> bool:
        """Allow an active bootstrap to finish before refusing an orphan journal."""
        deadline = time.monotonic() + timeout
        while True:
            exists, initializing = SQLiteEntry._sample(path)
            if not initializing:
                return exists
            if time.monotonic() >= deadline:
                raise snapshot_required()
            time.sleep(0.01)

    @staticmethod
    def install(
        *, engine: AsyncEngine, path: Path, busy_timeout: float, inspect_only: bool
    ) -> None:
        """Protect the first database access on each operation connection."""
        import aiosqlite  # noqa: PLC0415 - Selected only for the SQLite adapter.

        @event.listens_for(engine.sync_engine, "connect")
        def protect_text(connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
            if not isinstance(connection, AdaptedConnection):
                raise TypeError("An asynchronous SQLite connection is required")

            async def configure(driver: object) -> None:
                if not isinstance(driver, aiosqlite.Connection):
                    raise TypeError("An aiosqlite connection is required")
                driver.text_factory = _text

            connection.run_async(configure)

        if inspect_only:
            return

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
            exists, initializing = await asyncio.to_thread(SQLiteEntry._sample, path)
            if not exists or initializing:
                return False
            _ = await driver.execute_fetchall(statement)
            if statement == "BEGIN":
                # Deferred BEGIN alone does not acquire a shared lock.
                _ = await driver.execute_fetchall("PRAGMA schema_version")
            return True
