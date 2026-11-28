"""Map provider citations and claims back to their exact issued passages."""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ClaimExtractionPolicy,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    StageHelpers,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.policies.lookup_naming_policy import LOOKUP_NAME_PATTERN
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import (
        Iterator,
        Sequence,
    )

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.claims.bound_claims import BoundClaims
    from domain_kernel.discovery.application.schemas.claims.bound_repairs import BoundRepairs
    from domain_kernel.discovery.application.schemas.claims.claim import Claim
    from domain_kernel.discovery.application.schemas.claims.located_mention import LocatedMention
    from domain_kernel.discovery.application.schemas.claims.mention_input import MentionInput
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState


@final
class StageEvidence:
    """Map provider citations and claims back to their exact issued passages."""

    def __init__(self, *, state: ExecutionState) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state

    def anchor(self, *, anchor: Anchor, indexes: list[int]) -> Anchor | None:
        """Map a provider-local quotation to the exact captured passage."""
        quote = ClaimExtractionPolicy.normalized(anchor.quote)
        if not quote or not 1 <= anchor.citation <= len(indexes):
            return None

        i = indexes[anchor.citation - 1]
        part = self._state.part(i)
        if quote not in ClaimExtractionPolicy.normalized(part.text):
            return None

        matches = [
            physical
            for page in StageHelpers.native_pages(part) or ()
            if (physical := self._state.pages.get((part.evidence[0].source, page))) is not None
            and quote in ClaimExtractionPolicy.normalized(self._state.part(physical).text)
        ]
        if matches and (not self._state.stable_binding or len(matches) == 1):
            return Anchor(citation=matches[0], quote=anchor.quote)

        return Anchor(citation=i, quote=anchor.quote)

    def resolve(self, claim: Claim, indexes: list[int]) -> IdentifiedClaim | None:
        """Resolve a proposed claim only when all required citations can be reopened."""
        if (
            not re.fullmatch(LOOKUP_NAME_PATTERN, claim.name)
            or not claim.meaning.strip()
            or not claim.title.strip()
        ):
            return None

        if claim.kind == "relationship" and (not claim.source or not claim.target):
            return None

        if claim.kind == "concept" and (claim.source is not None or claim.target is not None):
            return None

        result = claim.model_copy(deep=True)
        for cited in (result, *result.conditions, *result.exceptions):
            resolved = [self.anchor(anchor=a, indexes=indexes) for a in cited.evidence]
            if not resolved or any(a is None for a in resolved):
                return None

            cited.evidence = [a for a in resolved if a is not None]

        if isinstance(result, IdentifiedClaim):
            return result

        return self.identify(result)

    def identify(self, claim: Claim) -> IdentifiedClaim:
        # Passage ordinals belong to one request. Hash resolved source identities instead.
        """Derive the stable claim identity and retain its supported qualifications."""
        groups: list[tuple[object, ...]] = []
        for qualified in (claim, *claim.conditions, *claim.exceptions):
            anchors: list[object] = []
            for a in qualified.evidence:
                evidence = self._state.part(a.citation).evidence[0]
                source = evidence.source
                anchors.append(
                    (
                        source.project_id,
                        source.source_id,
                        source.revision_id,
                        evidence.locator,
                        ClaimExtractionPolicy.normalized(a.quote),
                    )
                )

            groups.append(tuple(anchors))

        content = (
            claim.kind,
            claim.name,
            claim.title,
            claim.meaning,
            claim.source,
            claim.target,
            tuple(q.text for q in claim.conditions),
            tuple(q.text for q in claim.exceptions),
            tuple(groups),
        )
        if isinstance(claim, BoundClaim):
            content = (
                *content,
                claim.modality,
                evidence_binding.EvidenceBindingPolicy.qualifier_paths(claim.qualifiers),
                tuple((m.id, m.role) for m in (claim.mention, claim.subject, claim.object) if m),
            )

        digest = Hashing.hash_json(value=RecordCodec.to_value(value=content)).value.removeprefix(
            "sha256:"
        )

        return IdentifiedClaim.model_validate(
            {
                **claim.model_dump(include=set(IdentifiedClaim.model_fields)),
                "claim_id": "c-" + digest[:24],
            }
        )

    def _mentions(
        self,
        *,
        rows: Sequence[MentionInput],
        indexes: list[int],
    ) -> dict[str, LocatedMention]:
        """Collect only the endpoint mentions present in the captured evidence."""
        counts = Counter(row.ref for row in rows)
        result: dict[str, LocatedMention] = {}
        for row in rows:
            if (
                counts[row.ref] != 1
                or not row.ref.strip()
                or not 1 <= row.anchor.citation <= len(indexes)
            ):
                continue

            index = indexes[row.anchor.citation - 1]
            part = self._state.part(index)
            canonical = (
                physical
                for page in StageHelpers.native_pages(part) or ()
                if (physical := self._state.pages.get((part.evidence[0].source, page))) is not None
            )
            located = evidence_binding.EvidenceBindingPolicy.locate_mention(
                mention=row,
                index=index,
                part=self._state.part,
                canonical=canonical,
                approved=self._state.approved,
                require_unique_source=self._state.stable_binding,
            )
            if located is not None:
                result[row.ref] = self._bind_approved(mention=located)

        return result

    def _bind_approved(self, *, mention: LocatedMention) -> LocatedMention:
        """Bind a verified mention to its exact approved concept identity."""
        name = mention.approved_name
        if not self._state.stable_binding or name is None:
            return mention

        if name not in self._state.approved_keys:
            return mention.model_copy(update={"approved_name": None})

        index = mention.anchor.citation
        for clause in evidence_binding.EvidenceBindingPolicy.identity_clauses(
            quote=self._state.part(index).text,
            first=(StageHelpers.term_words(mention.anchor.quote),),
            second=(StageHelpers.term_words(name),),
        ):
            return mention.model_copy(
                update={"identity_witness": Anchor(citation=index, quote=clause.strip())}
            )

        return mention.model_copy(update={"approved_name": None})

    def bind(
        self, *, rows: BoundClaims | BoundRepairs, indexes: list[int]
    ) -> Iterator[tuple[str, BoundClaim | None, str | None]]:
        """Resolve both relationship endpoints to verified mentions and evidence."""
        mentions = self._mentions(rows=rows.mentions, indexes=indexes)
        for row in rows.claims:
            claim = (
                evidence_binding.EvidenceBindingPolicy.bind_claim(
                    row=row,
                    mentions=mentions,
                    indexes=indexes,
                    resolve=lambda anchor, passages: self.anchor(anchor=anchor, indexes=passages),
                    identify=self.identify,
                    include_participant_evidence=not self._state.stable_binding
                    or row.kind == "concept",
                )
                if re.fullmatch(LOOKUP_NAME_PATTERN, row.name)
                else None
            )
            detail = None
            if self._state.stable_binding and claim is not None and claim.kind == "relationship":
                if not self.supports_participants(claim=claim, evidence=claim.evidence):
                    detail = "The relationship evidence does not locate both exact participants."

                for mention in (claim.subject, claim.object):
                    if (
                        mention
                        and mention.identity_witness
                        and mention.identity_witness not in claim.evidence
                    ):
                        claim.evidence.append(mention.identity_witness)

            yield row.name, claim, detail

    def supports_participants(self, *, claim: BoundClaim, evidence: Sequence[Anchor]) -> bool:
        """Check that the cited evidence supports both selected participant roles."""
        return all(
            mention is not None
            and evidence_binding.EvidenceBindingPolicy.supports_mention(
                mention=mention, anchors=evidence, part=self._state.part
            )
            for mention in (claim.subject, claim.object)
        )

    def snippet_anchor(
        self, anchor: Anchor, indexes: list[int], inputs: list[InferenceInput]
    ) -> Anchor | None:
        """Verify the provider's quotation against the original passage snippet."""
        if not 1 <= anchor.citation <= len(inputs) or ClaimExtractionPolicy.normalized(
            anchor.quote
        ) not in ClaimExtractionPolicy.normalized(inputs[anchor.citation - 1].text):
            return None

        resolved = self.anchor(anchor=anchor, indexes=indexes)
        if resolved is None or not self._state.stable_binding:
            return resolved

        quote = evidence_binding.EvidenceBindingPolicy.exact_quote(
            text=self._state.part(resolved.citation).text,
            quote=resolved.quote,
        )

        return Anchor(citation=resolved.citation, quote=quote) if quote is not None else None
