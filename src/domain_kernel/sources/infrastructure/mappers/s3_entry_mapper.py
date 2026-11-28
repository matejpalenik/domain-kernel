"""Map S3 listing metadata and object revision guards to source entries."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.errors.source_read_error import SourceReadError
from domain_kernel.sources.application.contracts import ReaderLocation, SourceEntry, SourceEntryKind

if TYPE_CHECKING:
    from mypy_boto3_s3.type_defs import ListObjectsV2OutputTypeDef


@final
class S3EntryMapper:
    """Map S3 listing metadata and object revision guards to source entries."""

    @staticmethod
    def object_version(*, version: str | None, etag: str | None) -> str:
        """Use the immutable version ID when available and retain an opaque ETag guard otherwise."""
        if version and version != "null":
            return "version:" + version
        if etag:
            return "etag:" + etag
        raise SourceReadError(message="S3 did not return a usable object revision guard.")

    @staticmethod
    def _entry(  # noqa: PLR0913 - Keep all provider and reader scope inputs explicit.
        *,
        reader: str,
        scope: str,
        root_prefix: str,
        key: str,
        prefix: str,
        kind: SourceEntryKind,
        version: str | None = None,
    ) -> SourceEntry:
        """Reject invalid prefixes and map a child to a relative reader location."""
        if not key.startswith(prefix):
            raise SourceReadError(message="S3 returned a child outside the selected prefix.")
        leaf = (
            key[len(prefix) :].removesuffix("/")
            if kind is SourceEntryKind.FOLDER
            else key[len(prefix) :]
        )
        if not leaf or "/" in leaf or leaf in (".", ".."):
            raise SourceReadError(
                message="S3 returned a non-immediate child of the selected prefix."
            )
        return SourceEntry(
            location=ReaderLocation(reader=reader, path=key[len(root_prefix) :].rstrip("/")),
            kind=kind,
            provider_scope=scope,
            provider_item_id=key,
            provider_version=version,
        )

    @staticmethod
    def from_listing(
        *, page: ListObjectsV2OutputTypeDef, prefix: str, root_prefix: str, reader: str, scope: str
    ) -> list[SourceEntry]:
        """Map a listing page in provider order and skip its own folder marker."""
        items: list[SourceEntry] = []
        for row in page.get("Contents", []):
            key = row.get("Key", "")
            if key != prefix:
                etag = row.get("ETag", "")
                items.append(
                    S3EntryMapper._entry(
                        reader=reader,
                        scope=scope,
                        root_prefix=root_prefix,
                        key=key,
                        prefix=prefix,
                        kind=SourceEntryKind.FILE,
                        version=S3EntryMapper.object_version(version=None, etag=etag),
                    )
                )
        items.extend(
            S3EntryMapper._entry(
                reader=reader,
                scope=scope,
                root_prefix=root_prefix,
                key=row.get("Prefix", ""),
                prefix=prefix,
                kind=SourceEntryKind.FOLDER,
            )
            for row in page.get("CommonPrefixes", [])
        )
        return items
