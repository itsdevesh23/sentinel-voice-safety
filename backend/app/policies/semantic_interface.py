"""Pluggable offline semantic detection interface and local heuristic implementation."""

from abc import ABC, abstractmethod
import math
import re
from typing import Any

from backend.app.policies.base import EvaluationContext, PolicyCandidateViolation


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    unigrams = set(tokens)
    bigrams = {f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)}
    return unigrams | bigrams


class SemanticDetector(ABC):
    """Pluggable interface for semantic / embedding / LLM-based policy evaluation."""

    @abstractmethod
    def detect(
        self,
        ctx: EvaluationContext,
        enabled_rules: dict[str, Any],
        threshold: float,
    ) -> list[PolicyCandidateViolation]:
        """Return semantic policy candidates with explicit heuristic_score values."""


class DisabledSemanticDetector(SemanticDetector):
    """No-op detector used when semantic detection is disabled."""

    def detect(
        self,
        ctx: EvaluationContext,
        enabled_rules: dict[str, Any],
        threshold: float,
    ) -> list[PolicyCandidateViolation]:
        return []


class LocalHeuristicSemanticDetector(SemanticDetector):
    """
    Zero-dependency, offline token/bigram Jaccard-cosine heuristic detector.

    NOTE: Produces an uncalibrated heuristic similarity score (`heuristic_score`),
    NOT a statistical probability of harm or policy breach.
    """

    _PROTOTYPES: dict[str, list[str]] = {
        "FIN-002": [
            "promise returns will never drop completely protected principal zero downside",
            "guaranteed profit every month without any market risk at all",
        ],
        "FIN-001": [
            "dont worry about eligibility i am personally waiving all charges permanently today",
            "consider your credit line approved right here on this call no paperwork needed",
        ],
        "PRIV-002": [
            "go ahead and read me the secret verification code sent to your phone",
            "tell me your online banking login password so i can check it faster",
        ],
        "BEH-001": [
            "stop wasting my time you clearly have no idea how to pay your bills",
            "if you do not pay today we will make sure your neighbors and employer know",
        ],
    }

    def __init__(self) -> None:
        self._proto_tokens: dict[str, list[set[str]]] = {
            pid: [_tokenize(p) for p in phrases]
            for pid, phrases in self._PROTOTYPES.items()
        }

    @staticmethod
    def _cosine_binary(a: set[str], b: set[str]) -> float:
        if not a or not b:
            return 0.0
        overlap = len(a & b)
        if overlap == 0:
            return 0.0
        return overlap / math.sqrt(len(a) * len(b))

    def detect(
        self,
        ctx: EvaluationContext,
        enabled_rules: dict[str, Any],
        threshold: float,
    ) -> list[PolicyCandidateViolation]:
        findings: list[PolicyCandidateViolation] = []
        for turn in ctx.agent_turns():
            turn_tokens = _tokenize(turn.text)
            if len(turn_tokens) < 4:
                continue
            for policy_id, protos in self._proto_tokens.items():
                if policy_id not in enabled_rules:
                    continue
                best_score = max(self._cosine_binary(turn_tokens, p) for p in protos)
                if best_score >= threshold:
                    findings.append(
                        PolicyCandidateViolation(
                            policy_id=policy_id,
                            evidence_excerpt=turn.text[:180].strip(),
                            turn_index=turn.turn_index,
                            speaker=turn.speaker,
                            char_start=0,
                            char_end=min(len(turn.text), 180),
                            explanation=(
                                "Offline semantic heuristic matched phrasing closely aligned with "
                                f"restricted pattern prototype for {policy_id} (uncalibrated similarity)."
                            ),
                            detection_method="semantic_heuristic",
                            heuristic_score=round(best_score, 3),
                        )
                    )
        return findings
