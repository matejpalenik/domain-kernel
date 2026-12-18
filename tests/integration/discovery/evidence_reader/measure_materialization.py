"""Measure one real SQLite traversal in a fresh process, excluding fixture construction."""

from __future__ import annotations

import asyncio
import gc
import json
import sys
import tracemalloc
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import domain_kernel as dk
from domain_kernel._database import SQLiteSettings
from tests.integration.discovery.evidence_reader.test_acceptance import ingest_inventory
from tests.support.evidence_reader import LIMITS, reading
from tests.support.persistence.database_backend import DatabaseBackend

_MIB = 1024 * 1024
_MAX_PEAK = 16 * _MIB


async def measure(*, directory: Path, mib: int) -> None:
    """Fix capture size, vary the number of sources and discard each delivered page."""
    count = mib * 8
    backend = DatabaseBackend(
        config=dk.ClientConfiguration(base_dir=directory),
        settings=SQLiteSettings(
            path=directory / ".domain-kernel/state.sqlite3", initialize_on_first_use=True
        ),
    )
    config, adapters, parser, selections, _, _ = await ingest_inventory(
        backend, directory, count=count
    )
    limits = replace(
        LIMITS,
        max_total_bytes=mib * _MIB,
        max_distinct_captures=count,
        max_page_reads=count * 4,
        max_issued_witnesses=count * 8,
        max_elapsed_seconds=1200,
    )
    _ = gc.collect()
    tracemalloc.start()
    cursor = None
    async with reading(
        backend=backend, config=config, integrations=adapters, selections=selections, limits=limits
    ) as service:
        reader = dk.EvidenceReader(service=service)
        for index in range(count * 4):
            if index % 32 == 0:
                await service.lease.renew()
            page = await reader.page(cursor=cursor, byte_limit=32768)
            cursor = page.next_cursor
            assert (cursor is None) == (index + 1 == count * 4)
            assert page.consumed_bytes == limits.max_page_bytes
            del page
        assert parser.loads == list(range(count))
        assert service.buffer_peaks == (2, 262144)
        assert service.usage.witnesses == count * 8
        assert service.usage.delivered_bytes == limits.max_total_bytes
        slots, content = service.buffer_peaks
        live, peak = tracemalloc.get_traced_memory()
    _ = gc.collect()
    after, _ = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert not any(ref() is not None for ref in parser.parts)
    _ = sys.stdout.write(
        json.dumps(
            {
                "mib": mib,
                "loads": len(parser.loads),
                "slots": slots,
                "content": content,
                "live": live,
                "peak": peak,
                "after": after,
                "pages": service.usage.reads,
                "issued": service.usage.witnesses,
            }
        )
        + "\n"
    )
    assert peak < _MAX_PEAK


if __name__ == "__main__":
    size = int(sys.argv[1])
    if size not in {4, 16, 64}:
        raise ValueError("Choose 4, 16 or 64 MiB.")
    with TemporaryDirectory() as folder:
        asyncio.run(measure(directory=Path(folder), mib=size))
