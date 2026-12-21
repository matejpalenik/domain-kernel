"""Provision and verify the original files used by the recruitment notebook."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from pathlib import Path
from time import sleep
from typing import TYPE_CHECKING, Literal
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from pydantic import BaseModel

from domain_kernel import ContentHash, Iri, OntologyDocument, OntologyDocumentPin, OntologySyntax
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Sequence
    from http.client import HTTPResponse
    from typing import BinaryIO, Protocol

    class _OpenHttps(Protocol):
        """The HTTP response contract for the publisher GETs used here."""

        def __call__(self, request: Request, /, *, timeout: int) -> HTTPResponse: ...


ORIGINALS_ENV = "DOMAIN_KERNEL_TOUR_ORIGINALS"
ONTOLOGIES_ENV = "DOMAIN_KERNEL_TOUR_ONTOLOGIES"
LOMO_ENV = "DOMAIN_KERNEL_TOUR_LOMO"
DOCLING_ENV = "DOMAIN_KERNEL_TOUR_DOCLING_MODELS"
TABULAR_ENV = "DOMAIN_KERNEL_TOUR_TABULAR"
MANUFACTURING_ENV = "DK_TEST_MANUFACTURING_ORIGINALS"
FIXTURES = Path(__file__).parent / "fixtures"
type OntologyGroup = Literal["ontologies", "lomo"]
_LOGGER = logging.getLogger(__name__)
_BACKOFF_SECONDS = (5, 10, 20)
_MAX_WAIT_SECONDS = 90.0
_LAYOUT = {
    "ai-act-en": "official/ai-act-en.pdf",
    "ai-act-fr": "official/translations/ai-act-fr.pdf",
    "guidance": "interpretation/guidance.pdf",
    "wec": "stakeholder/wec.pdf",
}


class _Asset(BaseModel):
    id: str
    url: str
    size: int
    sha256: str


class _Manifest(BaseModel):
    assets: list[_Asset]


class _ManufacturingAsset(_Asset):
    relative_path: str
    edition: str
    page: int


class _ManufacturingManifest(BaseModel):
    assets: list[_ManufacturingAsset]


class _RdfAsset(_Asset):
    relative_path: str
    groups: tuple[OntologyGroup, ...]
    document_iri: str
    ontology_iri: str | None = None
    version_iri: str | None = None
    syntax: OntologySyntax


class _RdfManifest(BaseModel):
    assets: list[_RdfAsset]


@dataclass(frozen=True, kw_only=True)
class Original:
    """One exact original in the approved relative fixture tree."""

    relative_path: str
    digest: ContentHash


@dataclass(frozen=True, kw_only=True)
class ManufacturingOriginal(Original):
    """The pinned publisher edition and the exact selected PDF page."""

    identifier: str
    edition: str
    page: int


def _read(*, data: BinaryIO, asset: _Asset) -> bytes:
    payload = data.read(asset.size + 1)
    if (
        len(payload) != asset.size
        or Hashing.hash_bytes(content=payload).value != f"sha256:{asset.sha256}"
    ):
        message = f"Provide the original {asset.id} bytes matching the acquisition manifest."
        raise ValueError(message)
    return payload


def _download(*, asset: _Asset, open_https: _OpenHttps) -> bytes:
    if urlsplit(asset.url).scheme != "https":
        raise ValueError("Use a reviewed HTTPS original source.")
    agent = "Domain Kernel Tour/1.0 (https://github.com/matejpalenik/domain-kernel)"
    request = Request(asset.url, headers={"User-Agent": agent})  # noqa: S310 - HTTPS checked above.
    with open_https(request, timeout=30) as response:
        if urlsplit(response.url).scheme != "https":
            raise ValueError("Keep publisher acquisition on HTTPS.")
        return _read(data=response, asset=asset)


def _retry_delay(*, after: str | None, backoff: int) -> float:
    """Treat either form of Retry-After as a minimum delay."""
    value = (after or "").strip()
    if not value:
        return backoff
    if value.isascii() and value.isdecimal():
        return max(backoff, float(value))
    try:
        deadline = parsedate_to_datetime(value)
    except (ValueError, OverflowError):
        return backoff
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=UTC)
    return max(backoff, (deadline - datetime.now(UTC)).total_seconds())


def _acquire(*, asset: _Asset) -> bytes:
    """Retry only rate-limited GETs, with a finite wait budget for each original."""
    delays = iter(_BACKOFF_SECONDS)
    remaining = _MAX_WAIT_SECONDS
    while True:
        try:
            return _download(asset=asset, open_https=urlopen)
        except HTTPError as error:
            error.close()
            error.add_note(f"Downloading pinned original {asset.id}.")
            backoff = next(delays, None)
            if error.code != HTTPStatus.TOO_MANY_REQUESTS or backoff is None:
                raise
            delay = _retry_delay(after=error.headers.get("Retry-After"), backoff=backoff)
            if delay > remaining:
                raise
        _LOGGER.warning("Rate limited downloading %s. Retrying in %.1f seconds.", asset.id, delay)
        sleep(delay)
        remaining -= delay


def _read_original(
    *,
    root: Path,
    relative_path: str,
    asset: _Asset,
    download: bool,
) -> bytes:
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Keep the pinned original inside its provisioned directory.")
    path = root
    for part in relative.parts:
        path /= part
        if path.is_symlink() or path.is_junction():
            raise ValueError("Provide regular original fixture files without links.")
    if download and not path.exists():
        payload = _acquire(asset=asset)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as destination:
            _ = destination.write(payload)
    try:
        with path.open("rb") as source:
            return _read(data=source, asset=asset)
    except FileNotFoundError:
        message = f"Provision the pinned {asset.id} original in {relative_path}."
        raise ValueError(message) from None


def load_ontology_inputs(
    *,
    directory: Path,
    group: OntologyGroup,
    download: bool = False,
) -> dict[str, OntologyDocument]:
    """Read exact pinned semantic originals from the selected source group."""
    manifest = _RdfManifest.model_validate_json(
        (FIXTURES / "ontology-acquisition.json").read_bytes(),
    )
    root = directory.resolve()
    result: dict[str, OntologyDocument] = {}
    for asset in manifest.assets:
        if group in asset.groups:
            result[asset.id] = OntologyDocument(
                pin=OntologyDocumentPin(
                    document_iri=Iri(value=asset.document_iri),
                    ontology_iri=Iri(value=asset.ontology_iri) if asset.ontology_iri else None,
                    version_iri=Iri(value=asset.version_iri) if asset.version_iri else None,
                    content_hash=ContentHash(value=f"sha256:{asset.sha256}"),
                ),
                syntax=asset.syntax,
                payload=_read_original(
                    root=root,
                    relative_path=asset.relative_path,
                    asset=asset,
                    download=download,
                ),
            )
    return result


def load_originals(
    *,
    directory: Path,
    download: bool = False,
    identifiers: Sequence[str] | None = None,
) -> dict[str, Original]:
    """Provision or verify the requested publisher PDFs against their recorded pins."""
    manifest = _Manifest.model_validate_json(
        (FIXTURES / "acquisition.json").read_bytes(),
    )
    by_id = {item.id: item for item in manifest.assets}
    result: dict[str, Original] = {}
    root = directory.resolve()
    for identifier in _LAYOUT if identifiers is None else identifiers:
        relative_path = _LAYOUT[identifier]
        asset = by_id[identifier]
        if not _read_original(
            root=root,
            relative_path=relative_path,
            asset=asset,
            download=download,
        ).startswith(b"%PDF-"):
            raise ValueError("Provide the pinned original PDF file.")
        result[identifier] = Original(
            relative_path=relative_path,
            digest=ContentHash(value=f"sha256:{asset.sha256}"),
        )
    return result


def load_eli_workbook(*, directory: Path, download: bool = False) -> Original:
    """Verify the publisher workbook selected for the ELI table lesson."""
    manifest = _Manifest.model_validate_json(
        (FIXTURES / "acquisition.json").read_bytes(),
    )
    asset = next(item for item in manifest.assets if item.id == "eli-workbook")
    relative_path = "semantic/eli_ontology.xlsx"
    _ = _read_original(
        root=directory.resolve(),
        relative_path=relative_path,
        asset=asset,
        download=download,
    )
    return Original(relative_path=relative_path, digest=ContentHash(value=f"sha256:{asset.sha256}"))


def load_manufacturing_originals(
    *, directory: Path, download: bool = False
) -> tuple[ManufacturingOriginal, ...]:
    """Provision the two public maintenance editions with exact page selections."""
    manifest = _ManufacturingManifest.model_validate_json(
        (FIXTURES / "manufacturing-acquisition.json").read_bytes(),
    )
    originals: list[ManufacturingOriginal] = []
    for asset in manifest.assets:
        if not _read_original(
            root=directory.resolve(),
            relative_path=asset.relative_path,
            asset=asset,
            download=download,
        ).startswith(b"%PDF-"):
            raise ValueError("Provide the pinned maintenance PDF.")
        originals.append(
            ManufacturingOriginal(
                identifier=asset.id,
                edition=asset.edition,
                page=asset.page,
                relative_path=asset.relative_path,
                digest=ContentHash(value=f"sha256:{asset.sha256}"),
            )
        )
    return tuple(originals)


def read_eli_selection() -> bytes:
    """Return the checked derivative for offline profiling."""
    return (FIXTURES / "eli-metadata-selection.csv").read_bytes()


class _Options(argparse.Namespace):
    directory: Path = Path()
    download: bool = False
    group: str = "pdf"


def main() -> None:
    """Verify local inputs or explicitly acquire the originals from their publishers."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--directory", required=True, type=Path)
    _ = parser.add_argument("--download", action="store_true")
    _ = parser.add_argument(
        "--group", choices=("pdf", "ontologies", "lomo", "tabular", "manufacturing"), default="pdf"
    )
    options = parser.parse_args(namespace=_Options())
    group = options.group
    if group == "manufacturing":
        for original in load_manufacturing_originals(
            directory=options.directory, download=options.download
        ):
            _ = sys.stdout.write(
                f"{original.identifier} {original.digest.value} {original.relative_path}\n"
            )
        return
    if group == "tabular":
        workbook = load_eli_workbook(directory=options.directory, download=options.download)
        _ = sys.stdout.write(f"eli-workbook {workbook.digest.value} {workbook.relative_path}\n")
        return
    if group in ("ontologies", "lomo"):
        selected: OntologyGroup = "lomo" if group == "lomo" else "ontologies"
        for identifier, document in load_ontology_inputs(
            directory=options.directory,
            group=selected,
            download=options.download,
        ).items():
            _ = sys.stdout.write(f"{identifier} {document.pin.content_hash.value}\n")
        return
    originals = load_originals(directory=options.directory, download=options.download)
    for identifier, original in originals.items():
        _ = sys.stdout.write(f"{identifier} {original.digest.value} {original.relative_path}\n")


if __name__ == "__main__":
    main()
