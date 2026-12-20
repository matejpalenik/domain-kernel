"""Read the transferred release from a separate process with no producer workspace."""

import sys
from pathlib import Path
from typing import assert_type

import domain_kernel as dk


def read(*, payload: bytes, trusted: str) -> dk.Concept:
    """Validate bytes against the digest supplied by the test distributor."""
    bundle = dk.DomainModelBundle.deserialize(
        payload=payload, expected_payload_hash=dk.ContentHash(value=trusted)
    )
    if not dk.validate_bundle(bundle=bundle).valid:
        raise RuntimeError("Invalid transferred bundle")
    concept = bundle.get_concept(name="receipt")
    _ = assert_type(concept, dk.Concept)
    if bundle.get_concept(concept_id=concept.id) != concept:
        raise RuntimeError("Detached selectors disagree")
    return concept


if __name__ == "__main__":
    _ = read(payload=Path("release.json").read_bytes(), trusted=sys.argv[1])
    if set(sys.modules).intersection({"sqlite3", "sqlalchemy", "aiosqlite", "psycopg", "litellm"}):
        raise RuntimeError("Detached consumption opened a persistence or provider runtime")
