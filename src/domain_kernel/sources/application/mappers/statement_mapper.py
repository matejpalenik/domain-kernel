"""Map caller-supplied statements to their attributed capture representation."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.sources.domain.statements import StatementOrigin, StatementPayload

if TYPE_CHECKING:
    from datetime import datetime

    from domain_kernel.sources.application.contracts import Statement


@final
class StatementMapper:
    """Map caller-supplied statements to their attributed capture representation."""

    @staticmethod
    def from_statement(
        *, statement: Statement, actor: str, recorded_at: datetime
    ) -> StatementPayload:
        """Resolve attribution at ingestion with independent statement and capture times."""
        return StatementPayload(
            text=statement.text,
            origin=StatementOrigin(
                speaker=statement.speaker,
                recorded_by=actor if statement.recorded_by is None else statement.recorded_by,
                stated_at=statement.stated_at,
                recorded_at=recorded_at,
                context=statement.context,
                form=statement.form,
                intent=statement.intent,
            ),
        )
