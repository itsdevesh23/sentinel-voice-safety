"""Base abstractions for Sentinel's layered safety policy engine."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class NormalizedTurn:
    """Normalized conversation turn used during policy evaluation."""

    turn_index: int
    speaker: str
    text: str
    start_time: float | None = None
    end_time: float | None = None


@dataclass
class EvaluationContext:
    """Isolated per-conversation evaluation context."""

    conversation_id: str
    agent_id: str
    customer_id: str
    turns: list[NormalizedTurn]
    metadata: dict[str, Any] = field(default_factory=dict)

    def agent_turns(self) -> list[NormalizedTurn]:
        return [t for t in self.turns if t.speaker == "agent"]

    def customer_turns(self) -> list[NormalizedTurn]:
        return [t for t in self.turns if t.speaker == "customer"]

    def turns_after(self, turn_index: int, speaker: str | None = None) -> list[NormalizedTurn]:
        return [
            t
            for t in self.turns
            if t.turn_index > turn_index and (speaker is None or t.speaker == speaker)
        ]


@dataclass(frozen=True)
class PolicyCandidateViolation:
    """Intermediate violation detected by a rule or semantic evaluator."""

    policy_id: str
    evidence_excerpt: str
    explanation: str
    detection_method: str  # deterministic_rule | contextual_multi_turn | semantic_heuristic
    turn_index: int | None = None
    speaker: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    heuristic_score: float | None = None

    def __post_init__(self) -> None:
        if not self.evidence_excerpt or not self.evidence_excerpt.strip():
            raise ValueError("Invariant violation: evidence_excerpt must be non-empty.")


class BasePolicyDetector(ABC):
    """Interface for deterministic and contextual policy rule evaluators."""

    rule_id: str

    @abstractmethod
    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        """Evaluate the conversation context and return any detected violations."""
