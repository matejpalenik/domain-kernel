"""Commit to what the parser actually produced, independently of content retention."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.sources.domain.parsed import CellRange, ParsedTable
from domain_kernel.sources.domain.parsed_codec import part_value, table_body

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

    from domain_kernel.sources.domain.models import RetainedExcerpt, SourceProfile


def _frames(
    *, profile: SourceProfile, excerpts: Iterable[RetainedExcerpt], repeat_headers: bool
) -> Iterator[bytes]:
    """Frame canonical coordinates, selected coverage and typed citations in capture order."""
    source = profile.source
    yield RecordCodec.encode(
        value=(
            source.project_id,
            source.source_id,
            source.revision_id,
            profile.processing.fingerprint,
            tuple(profile.coverage),
        )
    )
    # FileParsing emits each spreadsheet's rows consecutively. A continuation
    # inherits only the preceding identical header, including after reloading.
    previous: tuple[str, Sequence[str]] | None = None
    for excerpt in excerpts:
        yield RecordCodec.encode(value=excerpt.evidence.id)
        part = excerpt.part
        if isinstance(part, ParsedTable) and isinstance(part.locator, CellRange):
            header = (part.name, part.columns)
            if header == previous and not repeat_headers:
                yield CanonicalJson.encode(value={"kind": "next_row", **table_body(table=part)})
                continue
            previous = header
        else:
            previous = None
        yield CanonicalJson.encode(value=part_value(part=part))


def evidence_digest(
    *, profile: SourceProfile, excerpts: Iterable[RetainedExcerpt], legacy_limit: int | None = None
) -> ContentHash:
    """Commit to exact evidence, optionally replaying a bounded full-row receipt."""
    digest = hashlib.sha256(b"domain-kernel/file-evidence/v1")
    for content in _frames(
        profile=profile, excerpts=excerpts, repeat_headers=legacy_limit is not None
    ):
        if legacy_limit is not None:
            legacy_limit -= 8 + len(content)
            if legacy_limit < 0:
                raise ResourceLimitError(message="Re-ingest the spreadsheet with shared headers.")
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return ContentHash(value=f"sha256:{digest.hexdigest()}")
