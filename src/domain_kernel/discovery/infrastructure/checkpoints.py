"""Private content-addressed state objects and atomic, run-scoped graph checkpoints."""

from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile


class Checkpoints:
    """Write private files through atomic replacement."""

    @staticmethod
    def write_private(*, path: Path, payload: bytes) -> None:
        """Publish complete owner-only bytes atomically."""
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            _ = stream.write(payload)

        temporary = Path(stream.name)

        try:
            _ = temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
