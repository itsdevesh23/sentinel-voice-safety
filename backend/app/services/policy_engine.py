"""Deterministic + contextual + optional semantic safety policy evaluation engine."""

from typing import Iterable

from backend.app.models.policy import PolicyRule
from backend.app.policies.base import (
    EvaluationContext,
    NormalizedTurn,
    PolicyCandidateViolation,
)
from backend.app.policies.detectors import DETECTOR_REGISTRY
from backend.app.policies.semantic_interface import (
    DisabledSemanticDetector,
    LocalHeuristicSemanticDetector,
    SemanticDetector,
)
from backend.app.schemas.conversation import ConversationIngestRequest


class PolicyEngine:
    """Stateless, deterministic evaluator orchestrating layered policy detectors."""

    def __init__(
        self,
        semantic_detector: SemanticDetector | None = None,
        enable_semantic: bool = True,
        semantic_threshold: float = 0.55,
    ) -> None:
        self.enable_semantic = enable_semantic
        self.semantic_threshold = semantic_threshold
        if semantic_detector is not None:
            self.semantic_detector = semantic_detector
        elif enable_semantic:
            self.semantic_detector = LocalHeuristicSemanticDetector()
        else:
            self.semantic_detector = DisabledSemanticDetector()

    @staticmethod
    def build_context(request: ConversationIngestRequest) -> EvaluationContext:
        """Create an isolated EvaluationContext for a single conversation."""
        normalized_turns = [
            NormalizedTurn(
                turn_index=t.turn_index if t.turn_index is not None else idx,
                speaker=t.speaker,
                text=t.text,
                start_time=t.start_time,
                end_time=t.end_time,
            )
            for idx, t in enumerate(request.transcript)
        ]
        return EvaluationContext(
            conversation_id=request.conversation_id,
            agent_id=request.agent_id,
            customer_id=request.customer_id,
            turns=normalized_turns,
            metadata=dict(request.metadata),
        )

    def evaluate(
        self,
        request: ConversationIngestRequest,
        rules: Iterable[PolicyRule],
    ) -> list[PolicyCandidateViolation]:
        """Evaluate enabled rules against a conversation and deduplicate overlapping hits."""
        ctx = self.build_context(request)
        enabled_rules = {r.rule_id: r for r in rules if r.enabled}
        if not enabled_rules or not ctx.turns:
            return []

        candidates: list[PolicyCandidateViolation] = []
        seen_spans: set[tuple[str, int | None, int | None, int | None]] = set()
        seen_rule_turns: set[tuple[str, int | None]] = set()

        # Layers 1 & 2: Deterministic and contextual multi-turn detectors
        for rule_id in sorted(enabled_rules.keys()):
            rule = enabled_rules[rule_id]
            detector = DETECTOR_REGISTRY.get(rule_id)
            if detector is None:
                continue
            hits = detector.evaluate(ctx, rule.config_json or {})
            for hit in hits:
                span_key = (hit.policy_id, hit.turn_index, hit.char_start, hit.char_end)
                if span_key not in seen_spans:
                    seen_spans.add(span_key)
                    seen_rule_turns.add((hit.policy_id, hit.turn_index))
                    candidates.append(hit)

        # Layer 4: Optional pluggable semantic heuristic detector
        if self.enable_semantic:
            semantic_hits = self.semantic_detector.detect(
                ctx=ctx,
                enabled_rules=enabled_rules,
                threshold=self.semantic_threshold,
            )
            for hit in semantic_hits:
                rule_turn_key = (hit.policy_id, hit.turn_index)
                if rule_turn_key not in seen_rule_turns:
                    seen_rule_turns.add(rule_turn_key)
                    candidates.append(hit)

        return candidates
