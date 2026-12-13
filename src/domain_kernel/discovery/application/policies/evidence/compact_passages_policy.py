"""Choose the evidence passages for a bounded compact discovery window."""

from __future__ import annotations

from itertools import chain, zip_longest
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.evidence.passage_ranking_policy import (
    PassageRankingPolicy,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput


class CompactPassagesPolicy:
    """Choose the evidence passages for a bounded compact discovery window."""

    @staticmethod
    def select(
        *,
        inputs: tuple[InferenceInput, ...],
        queries: tuple[str, ...],
        hints: tuple[int, ...],
        budget: int,
    ) -> tuple[int, ...]:
        """Select cited hits and same-source neighbors within the passage byte budget."""
        texts = tuple(part.text for part in inputs)
        lists = [
            PassageRankingPolicy.rank_passages(query=query, passages=texts, limit=5)
            for query in queries
        ]
        hits = tuple(
            dict.fromkeys(
                (*hints, *(i for tier in zip_longest(*lists) for i in tier if i is not None))
            )
        )
        neighbors = (
            j
            for i in hits
            for j in (i - 1, i + 1)
            if 0 <= j < len(inputs) and inputs[i].evidence[0].source == inputs[j].evidence[0].source
        )
        selected: dict[int, None] = {}
        for i in dict.fromkeys(chain(hits, neighbors)):
            size = len(texts[i].encode())
            if size <= budget:
                selected[i] = None
                budget -= size

        return tuple(selected)
