"""Check database administration through the installed, provider-free package."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import assert_type

import domain_kernel as dk


def actor() -> None:
    """Bind the host identity once, including private and named policy checks."""
    if dk.Client().actor != "local:default":
        raise RuntimeError("Unexpected private actor")
    policy = dk.AuthorizationPolicy(require_explicit_actor=True)
    config = dk.ClientConfiguration(authorization=policy)
    try:
        _ = dk.Client(config=config)
    except dk.AuthorizationError:
        pass
    else:
        raise RuntimeError("Missing actor accepted")
    if dk.Client(config=config, actor="warehouse:owner").actor != "warehouse:owner":
        raise RuntimeError("Unexpected named actor")


async def storage() -> None:
    """Initialize an explicit location and reopen the same project in another client."""
    path = Path("managed") / "projects.sqlite3"
    config = dk.ClientConfiguration(database=dk.SQLite(path=path))
    client = dk.Client(actor="warehouse:author", config=config)
    if {"sqlite3", "aiosqlite", "sqlalchemy", "psycopg"}.intersection(sys.modules):
        raise RuntimeError("SQLite configuration eagerly loaded persistence")
    inspection = await client.inspect_database()
    _ = assert_type(inspection, dk.DatabaseInspection)
    if inspection.status != "uninitialized" or path.parent.exists():
        raise RuntimeError("Inspection initialized an explicit location")
    try:
        _ = await client.list_projects()
    except dk.DatabaseCompatibilityError as error:
        if error.code != "database_uninitialized":
            raise
    else:
        raise RuntimeError("Explicit SQLite requires initialization")
    await client.initialize_database()
    if "psycopg" in sys.modules:
        raise RuntimeError("SQLite setup imported the optional PostgreSQL driver")
    project = await client.create_project(name="inventory")
    other = dk.Client(actor="warehouse:author", config=config)
    if (await other.get_project(name=project.name)).id != project.id:
        raise RuntimeError("Project identity changed on reopen")
    if (await other.inspect_database()).status != "ready" or not path.is_file():
        raise RuntimeError("The initialized location is unavailable")


if __name__ == "__main__":
    actor()
    asyncio.run(storage())
