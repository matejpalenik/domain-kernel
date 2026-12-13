"""Columns owned by the materialized reference pack."""

from typing import TypedDict

__all__ = ["_SelectedPackValues"]


class _SelectedPackValues(TypedDict):
    """The payload and matching pin fields shared by inserts and replacements."""

    key: str
    version: str
    content_hash: str
    payload: bytes
