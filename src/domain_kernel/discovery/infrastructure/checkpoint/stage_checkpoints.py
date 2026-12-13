"""Discovery stage checkpoints."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.infrastructure.checkpoint.checkpoint import Checkpoint
from domain_kernel.discovery.infrastructure.checkpoints import Checkpoints
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from pathlib import Path


_SHA256_HEX_LENGTH = 64


@final
class StageCheckpoints:
    """Resume a graph only against the same scope, revision and processing intent."""

    def __init__(self, *, directory: Path, key: str) -> None:
        """Select a private content-addressed object store and run pointer."""
        self._directory = directory
        self._pointer = directory / key

    def save(self, *, checkpoint: Checkpoint) -> None:
        """Publish state before advancing its pointer."""
        payload = checkpoint.model_dump_json().encode()
        digest = Hashing.hash_bytes(content=payload).value.removeprefix("sha256:")
        Checkpoints.write_private(path=self._directory / "objects" / digest, payload=payload)
        Checkpoints.write_private(path=self._pointer, payload=digest.encode())

    def load(self) -> Checkpoint | None:
        """Verify the complete object before restoring decisions or skipping any work."""
        if not self._pointer.exists():
            return None

        digest = self._pointer.read_text()
        if len(digest) != _SHA256_HEX_LENGTH or any(c not in "0123456789abcdef" for c in digest):
            raise InferenceError(message="Inspect the damaged graph checkpoint pointer.")

        payload = (self._directory / "objects" / digest).read_bytes()
        if Hashing.hash_bytes(content=payload).value != f"sha256:{digest}":
            raise InferenceError(message="The graph checkpoint failed its integrity check.")

        return Checkpoint.model_validate_json(payload)
