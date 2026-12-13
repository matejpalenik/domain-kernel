"""Map grounded entries to the citations available in a repair window."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    from collections.abc import Mapping

    from domain_kernel.discovery.application.schemas.compact.draft import _Draft
    from domain_kernel.discovery.application.schemas.compact.entry import _Entry


@final
class RepairViewMapper:
    """Render draft evidence in the current repair request's citation frame."""

    @staticmethod
    def from_draft(*, draft: _Draft, selected: tuple[int, ...]) -> dict[str, object]:
        """Render the draft using only citations available in the current repair window."""
        aliases = {original + 1: local for local, original in enumerate(selected, 1)}

        return {
            "concepts": [
                RepairViewMapper._entry(row=row, aliases=aliases) for row in draft.concepts
            ],
            "relationships": [
                RepairViewMapper._entry(row=row, aliases=aliases) for row in draft.relationships
            ],
            "questions": [
                RepairViewMapper._entry(row=row, aliases=aliases) for row in draft.questions
            ],
        }

    @staticmethod
    def _entry(*, row: _Entry, aliases: Mapping[int, int]) -> dict[str, object]:
        """Render one proposal in the local citation frame."""
        if (spans := row.verified) is not None:
            return {
                **row.model_dump(exclude={"witnesses", "record_binding"}),
                "witnesses": [item.id for item in spans.witnesses if item.passage in aliases],
                "outside_window_witnesses": sum(
                    item.passage not in aliases for item in spans.witnesses
                ),
                **({"record_binding": spans.roles.model_dump()} if spans.roles is not None else {}),
            }

        local = [
            {"citation": aliases[item.citation], "quote": item.quote}
            for item in row.witnesses
            if item.citation in aliases
        ]
        return {
            **row.model_dump(exclude={"witnesses", "record_binding"}),
            "witnesses": local,
            "outside_window_witnesses": len(row.witnesses) - len(local),
        }
