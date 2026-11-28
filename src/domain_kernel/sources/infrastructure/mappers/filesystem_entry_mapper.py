"""Map filesystem stat metadata to source identity, version, and entries."""

from __future__ import annotations

import stat
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, final

from domain_kernel.sources.application.contracts import ReaderLocation, SourceEntry, SourceEntryKind

if TYPE_CHECKING:
    import os


@final
class FilesystemEntryMapper:
    """Map filesystem stat metadata to source identity, version, and entries."""

    @staticmethod
    def identity(*, metadata: os.stat_result) -> str:
        """Capture the filesystem device and inode as the item identity."""
        return f"{metadata.st_dev}:{metadata.st_ino}"

    @staticmethod
    def version(*, metadata: os.stat_result) -> str:
        """Capture timestamps and size as the file revision guard."""
        return f"{metadata.st_mtime_ns}:{metadata.st_ctime_ns}:{metadata.st_size}"

    @staticmethod
    def _entry_kind(*, metadata: os.stat_result) -> SourceEntryKind:
        """Classify the entry from its mode without following links."""
        if stat.S_ISDIR(metadata.st_mode):
            return SourceEntryKind.FOLDER
        return SourceEntryKind.FILE if stat.S_ISREG(metadata.st_mode) else SourceEntryKind.LINK

    @staticmethod
    def from_stat(
        *, location: ReaderLocation, name: str, metadata: os.stat_result, scope: str, reader: str
    ) -> SourceEntry:
        """Build an immediate child entry from its captured filesystem metadata."""
        return SourceEntry(
            location=ReaderLocation(
                reader=reader, path=(PurePosixPath(location.path) / name).as_posix()
            ),
            kind=FilesystemEntryMapper._entry_kind(metadata=metadata),
            provider_scope=scope,
            provider_item_id=FilesystemEntryMapper.identity(metadata=metadata),
            provider_version=FilesystemEntryMapper.version(metadata=metadata),
        )
