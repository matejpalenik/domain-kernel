"""Bound the original object graph before encoding, then rebuild through exact SDK constructors."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from typing import TYPE_CHECKING, TypeIs, final

from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.discovery.domain.value_objects.definition_proposal import DefinitionProposal
from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.codecs.record_fields import RecordFields
from domain_kernel.shared.domain.codecs.record_restoration import RecordRestoration
from domain_kernel.shared.domain.entities.activity import Activity
from domain_kernel.shared.domain.entities.flow import Flow
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError

if TYPE_CHECKING:
    from collections.abc import Callable

    from domain_kernel.discovery.domain.value_objects.proposal_limits import ProposalLimits

type _Path = tuple[str | int, ...]
_MAX_DEPTH = 48
_MAX_BITS = 4096


@final
class ProposalSnapshotPolicy:
    """Check exact field types before normalization can hide mutable or mistyped values."""

    def __init__(self, *, limits: ProposalLimits) -> None:
        """Charge occurrences, including repeated references to shared objects."""
        self._limits = limits
        self._remaining = limits.max_bytes

    def snapshot(self, *, batch: ProposalBatch) -> ProposalBatch:
        """Return a detached result with no captured process or model links."""
        if type(batch) is not ProposalBatch:
            raise self._error(("batch",))
        if type(batch.proposals) is not tuple or len(batch.proposals) > self._limits.max_proposals:
            raise self._error(("proposals",), limit=True)
        for index, proposal in enumerate(batch.proposals):
            if type(proposal) is not DefinitionProposal:
                raise self._error(("proposals", index))
        result = self._copy(value=batch, path=())
        if type(result) is not ProposalBatch:
            raise self._error(("batch",))
        if len(RecordCodec.encode(value=result)) > self._limits.max_bytes:
            raise self._error(("batch",), limit=True)
        return result

    @staticmethod
    def _error(path: _Path, *, limit: bool = False) -> ProposalValidationError:
        """Keep private field values out of refusal diagnostics."""
        return ProposalValidationError(
            issue=Issue(
                path=path or ("batch",),
                code="proposal_limit" if limit else "invalid_proposal_value",
                message="Reduce the response size."
                if limit
                else "Supply an exact, valid SDK value.",
            )
        )

    @staticmethod
    def _tuple(value: object) -> TypeIs[tuple[object, ...]]:
        """Only native immutable sequences are valid output."""
        return type(value) is tuple

    def _copy(self, *, value: object, path: _Path) -> object:
        """Visit registered fields under the declared root with a bounded expansion."""
        if len(path) > _MAX_DEPTH or self._remaining <= 0:
            raise self._error(path, limit=True)
        self._remaining -= 1
        if self._tuple(value):
            if len(value) > self._limits.max_collection:
                raise self._error(path, limit=True)
            return tuple(self._copy(value=item, path=(*path, i)) for i, item in enumerate(value))
        if not is_dataclass(value) or isinstance(value, type):
            self._charge(value=value, path=path)
            if self._remaining < 0:
                raise self._error(path, limit=True)
            return value
        self._closed(value=value, path=path)
        return self._record(value=value, path=path)

    def _closed(self, *, value: object, path: _Path) -> None:
        """Reject opaque authority and extra fields before the constructor could omit them."""
        if not hasattr(value, "__dict__"):
            return
        names = set(vars(value)).difference(RecordFields.checks(record=type(value)))
        if isinstance(value, Activity):
            if value.referenced_definitions:
                raise self._error(path)
            names.difference_update(("_definitions", "_roles"))
        if isinstance(value, Flow):
            names.difference_update(("_nodes", "_conditions"))
        if names:
            raise self._error(path)

    def _record(self, *, value: object, path: _Path) -> object:
        """Reapply every constructor after checking the exact wire fields."""
        if not is_dataclass(value) or isinstance(value, type):
            raise self._error(path)
        record = type(value)
        checks = RecordFields.checks(record=record)
        attributes: dict[str, object] = {}
        read: Callable[[object, str], object] = object.__getattribute__
        for field in fields(value):
            child_path = (*path, field.name)
            try:
                item = read(value, field.name)
            except AttributeError:
                raise self._error(child_path) from None
            if self._tuple(item) and len(item) > self._limits.max_collection:
                raise self._error(child_path, limit=True)
            if not checks[field.name](item):
                raise self._error(child_path)
            attributes[field.name] = self._copy(value=item, path=child_path)
        try:
            return RecordRestoration.construct_record(record=record, attributes=attributes)
        except (ValueError, TypeError, ArithmeticError, DomainKernelError, LookupError):
            raise self._error(path) from None

    def _encode(self, *, value: str, path: _Path) -> None:
        """Refuse invalid UTF-8 before canonical serialization."""
        try:
            self._remaining -= len(value.encode()) - len(value)
        except UnicodeError:
            raise self._error(path) from None

    def _charge(self, *, value: object, path: _Path) -> None:
        """Bound scalar expansion, especially scientific notation, before formatting."""
        if isinstance(value, StrEnum) or value is None or type(value) in (date, datetime, bool):
            return
        if isinstance(value, (bytes, str)):
            self._remaining -= len(value)
            if type(value) is str and self._remaining >= 0:
                self._encode(value=value, path=path)
        elif type(value) is int:
            if value.bit_length() > _MAX_BITS:
                raise self._error(path, limit=True)
        elif type(value) is float:
            if not isfinite(value):
                raise self._error(path)
        elif type(value) is Decimal:
            if not value.is_finite():
                raise self._error(path)
            self._remaining -= max(abs(value.adjusted()), len(value.as_tuple().digits))
        else:
            raise self._error(path)
