"""Discovery facet repair."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.edits import _Edits
from domain_kernel.discovery.application.schemas.compact.facet_test import _FacetTest
from domain_kernel.discovery.application.schemas.compact.label_edit import _LabelEdit
from domain_kernel.discovery.application.schemas.compact.label_flag import _LabelFlag

__all__ = ["_FacetRepair"]


class _FacetRepair(_Edits):
    """Question check results and label changes returned after a focused repair."""

    checks: list[_FacetTest]
    label_edits: list[_LabelEdit]
    label_flags: list[_LabelFlag]
