"""Extract claims and cover remaining source passages within their budgets."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from itertools import chain
from time import monotonic
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.errors.inference_timeout_error import InferenceTimeoutError
from domain_kernel.discovery.application.errors.truncated_response_error import (
    TruncatedResponseError,
)
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    EXTRACT,
    INITIAL_EXTRACTION,
    OMISSIONS,
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.policies.coverage import (
    omission_windows_policy as omission_windows,
)
from domain_kernel.discovery.application.policies.endpoints import (
    endpoint_contract_policy as endpoint_contract,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.claims.bound_claims import BoundClaims
from domain_kernel.discovery.application.schemas.claims.bound_draft import BoundDraft
from domain_kernel.discovery.application.schemas.claims.claims import Claims
from domain_kernel.discovery.application.schemas.claims.finding import Finding
from domain_kernel.discovery.application.schemas.claims.unbound_relationship import (
    UnboundRelationship,
)
from domain_kernel.discovery.application.schemas.omissions.window import Window
from domain_kernel.discovery.application.schemas.omissions.window_receipt import WindowReceipt
from domain_kernel.discovery.infrastructure.langgraph.context import _Context
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    _BROAD_OMISSION_TIMEOUT,
    _RECOVERY_CALL_LIMIT,
    _RECOVERY_CONTEXT_LIMIT,
    _RECOVERY_FOCUS_LIMIT,
    _RECOVERY_QUALIFIER,
    _RECOVERY_SENTENCE,
    _RECOVERY_WINDOW_LIMIT,
    _RECOVERY_WINDOW_SIZE,
    _TARGETED_RECOVERY,
    StageHelpers,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import (
        Iterable,
        Mapping,
        Sequence,
    )

    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState
    from domain_kernel.discovery.infrastructure.langgraph.stage_evidence import StageEvidence
    from domain_kernel.discovery.infrastructure.langgraph.stage_inference import StageInference
    from domain_kernel.discovery.infrastructure.langgraph.state import _State
    from domain_kernel.discovery.infrastructure.langgraph.verification_stages import (
        VerificationStages,
    )


@final
class ExtractionStages:
    """Extract claims and cover remaining source passages within their budgets."""

    def __init__(
        self,
        *,
        state: ExecutionState,
        evidence: StageEvidence,
        inference: StageInference,
        verification: VerificationStages,
    ) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state
        self._evidence = evidence
        self._inference = inference
        self._verification = verification

    async def extract(self, state: _State) -> _State:
        """Extract the first batch of claims from the captured source frame."""
        return {
            "batches": await StageHelpers.complete_batches(
                self.mine(batch, i, omissions=False) for i, batch in enumerate(state["batches"])
            )
        }

    def _extraction_instructions(self, *, omissions: bool) -> str:
        """Select the captured provider instructions for primary or omission extraction."""
        return OMISSIONS + EXTRACT if omissions else INITIAL_EXTRACTION

    async def coverage(self, state: _State) -> _State:
        """Process the unexamined evidence in the existing extraction batches."""
        if self._state.config.resumable_omissions:
            batches: list[BatchResult] = []
            for number, batch in enumerate(state["batches"]):
                if self._state.broad_omission_timed_out:
                    self._finish_windows(
                        (self._window(i) for i in batch.passages), reason=_BROAD_OMISSION_TIMEOUT
                    )
                    batches.append(batch)
                else:
                    batches.append(await self.mine(batch, number, omissions=True))

            return {"batches": batches}

        return {
            "batches": await StageHelpers.complete_batches(
                self.mine(batch, i, omissions=True) for i, batch in enumerate(state["batches"])
            )
        }

    async def continue_coverage(self, _state: _State) -> _State:
        """Process only the uncompleted intervals from the pinned parent draft."""
        windows: dict[int, list[Window]] = defaultdict(list)
        for citation, start, end in self._state.request.discovery_continuation:
            window = Window(citation=citation, start=start, end=end)
            part = self._state.part(citation)
            if not part.is_table and end - start > omission_windows.MAX_CHARS:
                windows[citation].extend(
                    omission_windows.OmissionWindowsPolicy.partition(
                        text=part.text, window=window, width=omission_windows.MAX_CHARS
                    )
                )
            else:
                windows[citation].append(window)

        batches: list[BatchResult] = []
        for citation, selected in windows.items():
            batch = BatchResult(passages=[citation])
            await self._process_windows(batch=batch, windows=selected)
            batches.append(batch)

        return {"batches": batches}

    def _window(self, citation: int) -> Window:
        """Select the original passage window identified by the citation."""
        return Window(citation=citation, start=0, end=len(self._state.part(citation).text))

    def _finish_windows(self, windows: Iterable[Window], *, reason: str | None) -> None:
        """Retain completion or the exact reason a coverage window was deferred."""
        self._state.omission_windows.extend(
            WindowReceipt(citation=w.citation, start=w.start, end=w.end, reason=reason)
            for w in windows
        )

    async def _process_windows(self, *, batch: BatchResult, windows: list[Window]) -> None:
        """Process issued windows under the remaining call and time budget."""
        pending = list(reversed(windows))
        while pending:
            window = pending.pop()
            parent = self._state.part(window.citation)
            source = parent.evidence[0].source
            remaining = self._state.request.timeout_seconds - (monotonic() - self._state.started)
            reserve = min(90.0, self._state.request.timeout_seconds * 0.25)
            if (
                self._state.omission_calls[source] >= omission_windows.MAX_CALLS
                or remaining <= reserve
            ):
                self._finish_windows(
                    [window, *reversed(pending)], reason="Omission window budget exhausted."
                )
                return
            self._state.omission_calls[source] += 1
            excerpt = parent.text[window.start : window.end]
            if not excerpt.strip():
                self._finish_windows([window], reason=None)
                continue

            try:
                async with asyncio.timeout(remaining - reserve):
                    rows = await self._omit_window(batch=batch, window=window, excerpt=excerpt)
            except TruncatedResponseError:
                width = max(omission_windows.MIN_CHARS, len(excerpt) // 2)
                if width < len(excerpt) and not parent.is_table:
                    pending.extend(
                        reversed(
                            omission_windows.OmissionWindowsPolicy.partition(
                                text=parent.text, window=window, width=width
                            )
                        )
                    )
                else:
                    self._finish_windows(
                        [window], reason="Provider truncated the smallest omission window."
                    )
                continue
            except (InferenceError, TimeoutError) as error:
                self._finish_windows(
                    [window, *reversed(pending)],
                    reason=StageHelpers.omission_failure(error),
                )
                return

            self._finish_windows([window], reason=None)
            for row in rows.claims:
                if (
                    omission_windows.OmissionWindowsPolicy.covers(claim=row, text=excerpt)
                    and (claim := self._evidence.resolve(row, [window.citation])) is not None
                    and claim not in batch.candidates
                ):
                    batch.candidates.append(claim)

    async def _omit_window(
        self,
        *,
        batch: BatchResult,
        window: Window,
        excerpt: str,
    ) -> Claims:
        """Extract additional claims grounded in one selected omission window."""
        context: dict[str, object] = {
            "omission_window": window.model_dump(),
            "prior_claims": [
                (c.name, c.meaning, c.source, c.target)
                for c in batch.candidates
                if any(
                    a.citation == window.citation
                    and ClaimExtractionPolicy.normalized(a.quote)
                    in ClaimExtractionPolicy.normalized(excerpt)
                    for a in c.evidence
                )
            ],
        }
        if self._state.request.discovery_continuation:
            context["continuation_epoch"] = self._state.request.request_id

        if self._state.part(window.citation).is_table:
            context["column_headers"] = omission_windows.OmissionWindowsPolicy.table_header(
                text=self._state.part(window.citation).text
            )

        return await self._inference.call(
            stage=DiscoveryStage.COVERAGE,
            schema=Claims,
            indexes=[window.citation],
            prompt=self._state.request.instructions
            + "\n"
            + self._extraction_instructions(omissions=True),
            context=context,
            inputs=[
                InferenceInput(text=excerpt, evidence=self._state.part(window.citation).evidence)
            ],
            output_tokens=(
                None
                if self._state.deferred_omissions_use_provider_limit
                else omission_windows.MAX_TOKENS
            ),
            use_provider_output_limit=self._state.deferred_omissions_use_provider_limit,
        )

    async def targeted_coverage(self, state: _State) -> _State:
        """Recover supported concepts that remain missing after verification."""
        batches = state["batches"]
        known = self._state.approved | {
            claim.name for batch in batches for claim in batch.accepted if claim.kind == "concept"
        }
        recovered = await StageHelpers.complete_batches(
            self._recover_missing(batch=batch, number=i, known=known)
            for i, batch in enumerate(batches)
        )

        return {"batches": [*batches, *(b for b in recovered if b.candidates or b.findings)]}

    async def _recover_missing(
        self, *, batch: BatchResult, number: int, known: set[str]
    ) -> BatchResult:
        """Select and verify evidence for gaps in the current claim graph."""
        result = BatchResult(passages=batch.passages)
        edges = [claim for claim in batch.accepted if claim.kind == "relationship"]
        missing = {name for edge in edges for name in (edge.source, edge.target) if name} - known
        supported: dict[int, list[str]] = defaultdict(list)
        for edge in edges:
            for anchor in edge.evidence:
                supported[anchor.citation].append(ClaimExtractionPolicy.normalized(anchor.quote))

        focus = self._recovery_focus(passages=batch.passages, supported=supported)
        orphans = [c for c in edges if c.source in missing or c.target in missing]
        prior = [*orphans, *(c for c in edges if c not in orphans)][:_RECOVERY_CONTEXT_LIMIT]
        targets = list(
            dict.fromkeys([(a.citation, a.quote) for c in orphans for a in c.evidence] + focus)
        )
        admitted = targets[: _RECOVERY_WINDOW_SIZE * _RECOVERY_WINDOW_LIMIT]
        pending = [
            admitted[i : i + _RECOVERY_WINDOW_SIZE]
            for i in range(0, len(admitted), _RECOVERY_WINDOW_SIZE)
        ]
        candidates = list(batch.candidates)
        for _ in range(_RECOVERY_CALL_LIMIT):
            if not pending:
                break

            window = pending.pop(0)

            try:
                added = await self._mine_recovery_window(
                    window=window, missing=missing, prior=prior
                )
            except TruncatedResponseError:
                if len(window) > 1:
                    split = len(window) // 2
                    pending[0:0] = [window[:split], window[split:]]
                else:
                    citation = window[0][0]
                    result.findings.append(
                        Finding(
                            stage="coverage",
                            batch=number,
                            detail=f"Recovery of passage {citation} reached its output limit.",
                        )
                    )
                continue

            for claim in added:
                if claim not in candidates:
                    result.candidates.append(claim)
                    candidates.append(claim)

        deferred = len(targets) - len(admitted) + sum(len(window) for window in pending)
        if deferred:
            result.findings.append(
                Finding(
                    stage="coverage",
                    batch=number,
                    detail=f"Deferred {deferred} focused excerpt(s) at the recovery budget.",
                )
            )

        return await self._verification.check(result, number)

    async def _mine_recovery_window(
        self,
        *,
        window: Sequence[tuple[int, str]],
        missing: set[str],
        prior: Sequence[IdentifiedClaim],
    ) -> list[IdentifiedClaim]:
        """Request additional claims within the exact recovery evidence window."""
        indexes = list(dict.fromkeys(index for index, _ in window))
        snippets = [
            InferenceInput(
                text=StageHelpers.edge_context(
                    text=self._state.part(index).text, quotes=(q for i, q in window if i == index)
                ),
                evidence=self._state.part(index).evidence,
            )
            for index in indexes
        ]
        rows = await self._inference.call(
            stage=DiscoveryStage.COVERAGE,
            schema=Claims,
            prompt=self._state.request.instructions + "\n" + _TARGETED_RECOVERY + EXTRACT,
            indexes=indexes,
            inputs=snippets,
            context={
                "missing_endpoint_names": sorted(missing),
                "focus_excerpts": [
                    {"citation": indexes.index(index) + 1, "quote": quote}
                    for index, quote in window
                ],
                "prior_claims": [c.model_dump(exclude={"claim_id", "evidence"}) for c in prior],
            },
        )

        return [
            claim
            for row in rows.claims
            if (claim := self._evidence.resolve(row, indexes)) is not None
        ]

    def _recovery_focus(
        self, *, passages: Sequence[int], supported: Mapping[int, list[str]]
    ) -> list[tuple[int, str]]:
        """Choose the remaining terms to prioritize in targeted recovery."""
        uncovered: list[tuple[int, str]] = []
        qualified: list[tuple[int, str]] = []
        for index in passages:
            for part in _RECOVERY_SENTENCE.split(self._state.part(index).text):
                excerpt = ClaimExtractionPolicy.normalized(part)
                if not excerpt:
                    continue

                if not any(q in excerpt or excerpt in q for q in supported.get(index, ())):
                    uncovered.append((index, excerpt))
                elif _RECOVERY_QUALIFIER.search(excerpt):
                    qualified.append((index, excerpt))

        return (uncovered + qualified)[:_RECOVERY_FOCUS_LIMIT]

    async def _recover_passage(self, *, batch: BatchResult, citation: int) -> None:
        """Recover supported claims from one unexamined eligible passage."""
        parent = self._state.part(citation)
        window = self._window(citation)
        width = min(omission_windows.MAX_CHARS, max(omission_windows.MIN_CHARS, window.end // 2))
        windows = (
            omission_windows.OmissionWindowsPolicy.table_windows(text=parent.text, window=window)
            if parent.is_table
            else omission_windows.OmissionWindowsPolicy.partition(
                text=parent.text, window=window, width=width
            )
        )
        await self._process_windows(batch=batch, windows=windows)

    async def mine(self, batch: BatchResult, number: int, *, omissions: bool) -> BatchResult:
        """Extract and retain claims within the issued batch and provider limits."""
        result = batch.model_copy(deep=True)
        pending = [batch.passages]
        while pending:
            passages = pending.pop()
            frame = self._split_context(primary=passages, batch=batch.passages)

            try:
                rows = await self._mine_passages(
                    batch=batch, passages=frame, omissions=omissions, primary=passages
                )
            except TruncatedResponseError:
                if len(passages) == 1:
                    if omissions and self._state.config.resumable_omissions:
                        await self._recover_passage(batch=result, citation=passages[0])
                        continue
                    raise

                split = len(passages) // 2
                pending.extend((passages[split:], passages[:split]))
                result.findings.append(
                    Finding(
                        stage="coverage" if omissions else "extract",
                        batch=number,
                        detail="Split a truncated extraction at original passage boundaries.",
                    )
                )
                continue
            except (InferenceTimeoutError, TimeoutError):
                if not omissions or not self._state.config.resumable_omissions:
                    raise

                self._state.broad_omission_timed_out = True
                self._finish_windows(
                    (
                        self._window(i)
                        for i in chain(passages, chain.from_iterable(reversed(pending)))
                    ),
                    reason=_BROAD_OMISSION_TIMEOUT,
                )
                result.findings.append(
                    Finding(stage="coverage", batch=number, detail=_BROAD_OMISSION_TIMEOUT)
                )
                break

            if omissions and self._state.config.resumable_omissions:
                self._finish_windows((self._window(i) for i in passages), reason=None)

            self._retain_rows(
                result=result,
                rows=rows,
                passages=frame,
                number=number,
                primary=passages if frame != passages else None,
            )
        return result

    def _split_context(self, *, primary: list[int], batch: list[int]) -> list[int]:
        """Add only adjacent captured passages allowed by the split-context profile."""
        if not self._state.config.preserve_split_context or primary == batch:
            return primary

        first, last = primary[0], primary[-1]
        neighbors = {
            index
            for center, index in ((first, first - 1), (last, last + 1))
            if index in batch
            and self._state.part(index).evidence[0].source
            == self._state.part(center).evidence[0].source
        }

        return sorted(set(primary) | neighbors)

    def _retain_rows(
        self,
        *,
        result: BatchResult,
        rows: Claims | BoundClaims,
        passages: list[int],
        number: int,
        primary: list[int] | None = None,
    ) -> None:
        """Retain source-bound claim rows and record unresolved relationship endpoints."""
        resolved = (
            self._evidence.bind(rows=rows, indexes=passages)
            if isinstance(rows, BoundClaims)
            else ((row.name, self._evidence.resolve(row, passages), None) for row in rows.claims)
        )
        for original, (name, claim, detail) in zip(rows.claims, resolved, strict=True):
            if primary is not None and not any(
                1 <= anchor.citation <= len(passages) and passages[anchor.citation - 1] in primary
                for anchor in original.evidence
            ):
                continue

            if claim is None:
                if self._state.stable_binding and isinstance(original, BoundDraft):
                    self._hold_unbound(batch=result, row=original, indexes=passages)

                result.findings.append(
                    Finding(
                        stage="lineage",
                        batch=number,
                        name=name,
                        detail="Check cited occurrences, participant IDs and qualifiers."
                        if self._state.config.binding_contract is not None
                        else "Check claim shape and exact supporting quotations.",
                    )
                )
            elif detail is not None and isinstance(claim, BoundClaim):
                result.held.append(claim)
                result.findings.append(
                    Finding(
                        stage="binding",
                        batch=number,
                        name=name,
                        claim_id=claim.claim_id,
                        detail=detail,
                    )
                )
            elif claim not in result.candidates:
                result.candidates.append(claim)

    def _hold_unbound(self, *, batch: BatchResult, row: BoundDraft, indexes: list[int]) -> None:
        """Retain an unresolved edge with the evidence that can be reopened."""
        if row.kind != "relationship":
            return

        anchors = [self._evidence.anchor(anchor=anchor, indexes=indexes) for anchor in row.evidence]
        evidence = [anchor for anchor in anchors if anchor is not None]
        identity = Hashing.hash_json(
            value=RecordCodec.to_value(
                value=(
                    self._state.request.scope,
                    row.name,
                    row.meaning,
                    tuple((self._state.part(a.citation).evidence[0], a.quote) for a in evidence),
                    tuple(self._state.part(i).evidence[0].id for i in indexes)
                    if not evidence
                    else (),
                )
            )
        ).value
        batch.unbound.append(UnboundRelationship(claim_id=identity, evidence=evidence))

    async def _mine_passages(
        self, *, batch: BatchResult, passages: list[int], omissions: bool, primary: list[int]
    ) -> Claims | BoundClaims:
        """Collect and verify candidate rows against the selected source passages."""
        context: dict[str, object] = {}
        if omissions:
            existing = _Context.model_validate_json(self._state.request.context_json or "{}")
            known = {c.name for c in batch.candidates if c.kind == "concept"}
            known.update(c.name for c in existing.approved_meanings if c.kind == "concept")
            context["prior_claims"] = [
                evidence_binding.EvidenceBindingPolicy.coverage_claim(c)
                if isinstance(c, BoundClaim)
                else (c.name, c.meaning, c.source, c.target)
                for c in batch.candidates
            ]
            context["unresolved_endpoint_names"] = sorted(
                {name for c in batch.candidates for name in (c.source, c.target) if name} - known
            )
            if self._state.config.mention_detector:
                context["mention_profile"] = self._state.config.mention_detector.profile
                context["mentions"] = [
                    {"citation": n, **hint.model_dump()}
                    for n, i in enumerate(passages, 1)
                    for hint in self._state.config.mention_detector(self._state.part(i).text)
                ]

        stage = DiscoveryStage.COVERAGE if omissions else DiscoveryStage.EXTRACT
        prompt = (
            self._state.request.instructions
            + "\n"
            + self._extraction_instructions(omissions=omissions)
        )
        if primary != passages:
            context["primary_passages"] = [
                i for i, passage in enumerate(passages, 1) if passage in primary
            ]
            prompt += PromptLoader.read(name="fragments/primary-passages.md")

        if self._state.uses_mention_table:
            instructions = evidence_binding.MINING
            if self._state.stable_binding:
                instructions += endpoint_contract.MINING

            return await self._inference.call(
                stage=stage,
                schema=BoundClaims,
                prompt=f"{prompt}\n{instructions}",
                indexes=passages,
                context=context,
            )

        return await self._inference.call(
            stage=stage,
            schema=Claims,
            prompt=prompt,
            indexes=passages,
            context=context,
        )
