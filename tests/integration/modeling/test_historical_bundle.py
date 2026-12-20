"""Retain genuine historical releases only as unsupported inputs."""

from pathlib import Path

import pytest

from domain_kernel import DomainModelBundle, UnsupportedBundleVersionError

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("filename", ["published_v1.json", "published_descriptive_process.json"])
def test_historical_wire_one_is_explicitly_unsupported(filename: str) -> None:
    payload = (Path(__file__).parent / "fixtures" / filename).read_bytes()
    with pytest.raises(UnsupportedBundleVersionError):
        _ = DomainModelBundle.deserialize(payload=payload)
