"""Closed JSON Schema subset for inert authored constraints."""

from __future__ import annotations

import json
from math import isfinite
from typing import TYPE_CHECKING, TypeIs

from domain_kernel.modeling.domain.json_schema import JSON_SCHEMA_DIALECT

if TYPE_CHECKING:
    from collections.abc import Callable

_MAX_DEPTH = 24
_TYPES = frozenset(("string", "number", "integer", "boolean", "array", "object", "null"))
_COUNTS = frozenset(
    ("minLength", "maxLength", "minItems", "maxItems", "minProperties", "maxProperties")
)
_BOUNDS = frozenset(("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"))


class ProposalSchemaPolicy:
    """Check admitted keyword shapes without fetching resources or validating instances."""

    @staticmethod
    def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        """Reject ambiguous keyword or property declarations."""
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError
        return result

    @staticmethod
    def _mapping(value: object) -> TypeIs[dict[str, object]]:
        """Only JSON object keys produced by the decoder enter this walk."""
        return type(value) is dict

    @staticmethod
    def _list(value: object) -> TypeIs[list[object]]:
        """Recognize arrays from the bounded JSON decoder."""
        return type(value) is list

    @staticmethod
    def _number(token: str) -> float:
        """Reject both non-standard constants and overflowing exponents."""
        number = float(token)
        if not isfinite(number):
            raise ValueError
        return number

    @classmethod
    def check(cls, *, text: str) -> None:
        """Permit local structural schemas without resolution, regex or extension keywords."""
        parse: Callable[..., object] = json.loads
        root = parse(
            text, object_pairs_hook=cls._object, parse_float=cls._number, parse_constant=cls._number
        )
        cls._schema(value=root, depth=0)

    @classmethod
    def _schema(cls, *, value: object, depth: int) -> None:
        """Follow schema positions only. Literal property names cannot introduce keywords."""
        if depth > _MAX_DEPTH or not cls._mapping(value):
            raise ValueError
        for key, item in value.items():
            if key == "properties" and cls._mapping(item):
                for member in item.values():
                    cls._schema(value=member, depth=depth + 1)
            elif key in ("additionalProperties", "items"):
                if type(item) is not bool:
                    cls._schema(value=item, depth=depth + 1)
            elif key in ("anyOf", "allOf", "oneOf") and cls._list(item) and item:
                for alternative in item:
                    cls._schema(value=alternative, depth=depth + 1)
            elif not cls._keyword(key=key, item=item):
                raise ValueError

    @classmethod
    def _keyword(cls, *, key: str, item: object) -> bool:
        """Reject unknown keywords and invalid primitive keyword types."""
        if key in _COUNTS:
            return type(item) is int and item >= 0
        if key in _BOUNDS or key == "multipleOf":
            return type(item) in (int, float) and (
                key != "multipleOf" or (isinstance(item, (int, float)) and item > 0)
            )
        if key in ("type", "enum", "required"):
            return cls._selection(key=key, item=item)
        return (
            key == "const"
            or (key == "$schema" and item == JSON_SCHEMA_DIALECT)
            or (key in ("description", "title") and type(item) is str)
            or (key == "uniqueItems" and type(item) is bool)
        )

    @classmethod
    def _selection(cls, *, key: str, item: object) -> bool:
        """Recognize literal alternatives, standard type names and required property names."""
        if key == "type" and type(item) is str:
            return item in _TYPES
        if not cls._list(item):
            return False
        if key == "enum":
            return bool(item)
        if not all(type(name) is str for name in item) or len(set(item)) != len(item):
            return False
        return key == "required" or (bool(item) and all(name in _TYPES for name in item))
