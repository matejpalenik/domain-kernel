"""Exercise rate limits at the publisher boundary with an isolated ontology manifest."""

from __future__ import annotations

import json
from email.message import Message
from hashlib import sha256
from http import HTTPStatus
from io import BytesIO
from typing import TYPE_CHECKING, final
from urllib.error import HTTPError
from urllib.response import addinfourl

import pytest

from examples.notebooks import originals

if TYPE_CHECKING:
    from pathlib import Path
    from urllib.request import Request

_URL = "https://publisher.example/ontology.ttl"
_PAYLOAD = b"<urn:example> a <http://www.w3.org/2002/07/owl#Ontology> ."


@final
class _Publisher:
    def __init__(self) -> None:
        self.failures: list[HTTPError] = []
        self.waits: list[float] = []
        self.payload = _PAYLOAD
        self.requests = 0

    def fail(self, *, status: HTTPStatus = HTTPStatus.TOO_MANY_REQUESTS, after: str = "") -> None:
        headers = Message()
        if after:
            headers["Retry-After"] = after
        self.failures.append(HTTPError(_URL, status, status.phrase, headers, None))

    def open(self, request: Request, *, timeout: int) -> addinfourl:
        assert request.full_url == _URL
        assert timeout > 0
        self.requests += 1
        if self.failures:
            raise self.failures.pop(0)
        return addinfourl(BytesIO(self.payload), Message(), _URL)


@pytest.fixture
def publisher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Publisher:
    asset = {
        "id": "test",
        "url": _URL,
        "document_iri": _URL,
        "groups": ["ontologies"],
        "relative_path": "test.ttl",
        "size": len(_PAYLOAD),
        "sha256": sha256(_PAYLOAD).hexdigest(),
        "syntax": "turtle",
    }
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    _ = (fixtures / "ontology-acquisition.json").write_text(json.dumps({"assets": [asset]}))
    source = _Publisher()
    monkeypatch.setattr(originals, "FIXTURES", fixtures)
    monkeypatch.setattr(originals, "urlopen", source.open)
    monkeypatch.setattr(originals, "sleep", source.waits.append)
    return source


def test_ontology_respects_retry_after_and_reopens_verified_file(
    tmp_path: Path, publisher: _Publisher
) -> None:
    publisher.fail(after="12")
    publisher.fail(after="invalid")

    inputs = originals.load_ontology_inputs(directory=tmp_path, group="ontologies", download=True)

    assert publisher.waits == [12, 10]
    assert inputs["test"].payload == _PAYLOAD
    assert originals.load_ontology_inputs(directory=tmp_path, group="ontologies") == inputs
    assert publisher.requests == len(publisher.waits) + 1


def test_persistent_rate_limit_stops_without_a_partial_file(
    tmp_path: Path, publisher: _Publisher
) -> None:
    for _ in range(4):
        publisher.fail()

    with pytest.raises(HTTPError, match="429"):
        _ = originals.load_ontology_inputs(directory=tmp_path, group="ontologies", download=True)

    assert publisher.waits == [5, 10, 20]
    assert not (tmp_path / "test.ttl").exists()


def test_retry_after_cannot_extend_the_cumulative_wait_budget(
    tmp_path: Path, publisher: _Publisher
) -> None:
    publisher.fail(after="60")
    publisher.fail(after="31")

    with pytest.raises(HTTPError, match="429"):
        _ = originals.load_ontology_inputs(directory=tmp_path, group="ontologies", download=True)

    assert publisher.waits == [60]
    assert not (tmp_path / "test.ttl").exists()


@pytest.mark.parametrize(
    ("status", "after"),
    [
        (HTTPStatus.NOT_FOUND, "10"),
        (HTTPStatus.TOO_MANY_REQUESTS, "3600"),
        (HTTPStatus.TOO_MANY_REQUESTS, "Thu, 01 Jan 2099 00:00:00 GMT"),
    ],
)
def test_permanent_error_or_excessive_wait_fails_immediately(
    tmp_path: Path, publisher: _Publisher, status: HTTPStatus, after: str
) -> None:
    publisher.fail(status=status, after=after)

    with pytest.raises(HTTPError) as failure:
        _ = originals.load_ontology_inputs(directory=tmp_path, group="ontologies", download=True)

    assert failure.value.code == status
    assert not publisher.waits
    assert not (tmp_path / "test.ttl").exists()


def test_rate_limit_recovery_still_rejects_substituted_bytes(
    tmp_path: Path, publisher: _Publisher
) -> None:
    publisher.fail()
    publisher.payload = _PAYLOAD.swapcase()

    with pytest.raises(ValueError, match="matching the acquisition manifest"):
        _ = originals.load_ontology_inputs(directory=tmp_path, group="ontologies", download=True)

    assert publisher.waits == [5]
    assert publisher.requests == len(publisher.waits) + 1
    assert not (tmp_path / "test.ttl").exists()
