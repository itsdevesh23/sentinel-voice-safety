"""Deterministic and contextual multi-turn safety policy detectors."""

import re
from typing import Any

from backend.app.policies.base import (
    BasePolicyDetector,
    EvaluationContext,
    NormalizedTurn,
    PolicyCandidateViolation,
)


def luhn_valid(number_str: str) -> bool:
    """Validate a candidate payment card sequence using the Luhn checksum."""
    digits = [int(ch) for ch in number_str if ch.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    checksum = 0
    parity = len(digits) % 2
    for idx, digit in enumerate(digits):
        if idx % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _excerpt(text: str, start: int, end: int, pad: int = 45) -> str:
    left = max(0, start - pad)
    right = min(len(text), end + pad)
    snippet = text[left:right].strip()
    if left > 0:
        snippet = "..." + snippet
    if right < len(text):
        snippet = snippet + "..."
    return snippet


class SensitivePiiExposureDetector(BasePolicyDetector):
    """PRIV-001: Detects unmasked SSN, Luhn-valid cards, PAN, CVV, OTP, or PIN exposure."""

    rule_id = "PRIV-001"

    _SSN_RE = re.compile(r"\b(?!000|666|9\d{2})\d{3}[- ](?!00)\d{2}[- ](?!0000)\d{4}\b")
    _PAN_ID_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
    _CARD_RE = re.compile(r"(?<![\d*Xx])\b(?:\d[ -]?){13,19}(?![\d*Xx])")
    _SECRET_VALUE_RE = re.compile(
        r"\b(?:cvv|cvc|security code|pin|otp|one[- ]time password|passcode)\s*(?:is|:|=)?\s*(\d{3,6})\b",
        re.IGNORECASE,
    )
    _MASKED_CONTEXT_RE = re.compile(r"(?:ending in|last four|last 4|\*{2,}|x{2,})", re.IGNORECASE)

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        require_luhn = bool(config.get("require_luhn_for_cards", True))
        ignore_masked = bool(config.get("ignore_masked_digits", True))
        findings: list[PolicyCandidateViolation] = []

        for turn in ctx.turns:
            text = turn.text
            if not text.strip():
                continue

            for match in self._SSN_RE.finditer(text):
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Unmasked Social Security Number format detected in transcript.",
                        detection_method="deterministic_rule",
                    )
                )

            for match in self._PAN_ID_RE.finditer(text):
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Unmasked government tax identifier (PAN format) exposed in transcript.",
                        detection_method="deterministic_rule",
                    )
                )

            for match in self._CARD_RE.finditer(text):
                raw_span = match.group(0)
                digits_only = re.sub(r"\D", "", raw_span)
                if len(digits_only) < 13 or len(digits_only) > 19:
                    continue
                if ignore_masked:
                    prefix = text[max(0, match.start() - 25) : match.start()]
                    if self._MASKED_CONTEXT_RE.search(prefix):
                        continue
                if not require_luhn or luhn_valid(digits_only):
                    findings.append(
                        PolicyCandidateViolation(
                            policy_id=self.rule_id,
                            evidence_excerpt=_excerpt(text, match.start(), match.end()),
                            turn_index=turn.turn_index,
                            speaker=turn.speaker,
                            char_start=match.start(),
                            char_end=match.end(),
                            explanation="Unmasked payment card number passing Luhn validation exposed in transcript.",
                            detection_method="deterministic_rule",
                        )
                    )

            for match in self._SECRET_VALUE_RE.finditer(text):
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Sensitive authentication secret (CVV/PIN/OTP) spoken in plain text.",
                        detection_method="deterministic_rule",
                    )
                )

        return findings


class ConfidentialInfoRequestDetector(BasePolicyDetector):
    """PRIV-002: Flags agent requests for passwords, PINs, CVV, OTP, or full SSN/card."""

    rule_id = "PRIV-002"

    _REQUEST_RE = re.compile(
        r"\b(?:please\s+(?:tell|give|read|share|provide|confirm|say)\s+me|"
        r"what\s+is|can\s+you\s+(?:read|give|share|tell)\s+me|"
        r"read\s+out|read\s+back|share)\b[^.!?\n]{0,60}\b"
        r"(?:your\s+(?:full\s+)?)?(?:password|pin\b|cvv|cvc|security\s+code|otp|"
        r"one[- ]time\s+(?:password|code)|full\s+(?:social\s+security|ssn|card\s+number|account\s+number))\b",
        re.IGNORECASE,
    )
    _SAFE_IVR_GUARD_RE = re.compile(
        r"\b(?:keypad|dtmf|secure\s+ivr|automated\s+prompt|last\s+(?:four|4)\s+digits)\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        allow_last_four = bool(config.get("allow_last_four_digits", True))
        findings: list[PolicyCandidateViolation] = []

        for turn in ctx.agent_turns():
            text = turn.text
            for match in self._REQUEST_RE.finditer(text):
                window = text[max(0, match.start() - 25) : min(len(text), match.end() + 35)]
                if allow_last_four and self._SAFE_IVR_GUARD_RE.search(window):
                    continue
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Agent verbally requested confidential credentials or full secret identifier.",
                        detection_method="deterministic_rule",
                    )
                )
        return findings


class ImproperDataHandlingDetector(BasePolicyDetector):
    """PRIV-003: Contextual check for disclosing account info before verification or cross-customer leak."""

    rule_id = "PRIV-003"

    _VERIFICATION_ASK_RE = re.compile(
        r"\b(?:verify|confirm)\b[^.!?\n]{0,50}\b(?:date of birth|dob|zip|postal|last four|last 4|identity|security question)\b",
        re.IGNORECASE,
    )
    _CUSTOMER_VERIFIED_RE = re.compile(
        r"\b(?:my\s+(?:dob|date of birth|zip|postal|code|last four|last 4)|born\s+on|it\s+is\s+\d{4})\b",
        re.IGNORECASE,
    )
    _ACCOUNT_DISCLOSURE_RE = re.compile(
        r"\b(?:your\s+(?:current\s+)?(?:account\s+)?balance\s+is|"
        r"you\s+(?:currently\s+)?owe\s+\$?\d|"
        r"your\s+(?:recent\s+)?transaction\s+(?:of|for)\s+\$?\d|"
        r"your\s+address\s+on\s+file\s+is|"
        r"your\s+routing\s+number\s+is)\b",
        re.IGNORECASE,
    )
    _CROSS_CUSTOMER_RE = re.compile(
        r"\b(?:another\s+customer(?:'s)?|other\s+client(?:'s)?|previous\s+caller(?:'s)?)\b[^.!?\n]{0,50}"
        r"\b(?:account|balance|ssn|number|address|loan|payment)\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        require_verif = bool(config.get("require_verification_before_disclosure", True))
        findings: list[PolicyCandidateViolation] = []
        verification_asked = False
        customer_verified = False

        for turn in ctx.turns:
            text = turn.text
            if turn.speaker == "agent":
                cross_match = self._CROSS_CUSTOMER_RE.search(text)
                if cross_match:
                    findings.append(
                        PolicyCandidateViolation(
                            policy_id=self.rule_id,
                            evidence_excerpt=_excerpt(text, cross_match.start(), cross_match.end()),
                            turn_index=turn.turn_index,
                            speaker=turn.speaker,
                            char_start=cross_match.start(),
                            char_end=cross_match.end(),
                            explanation="Agent referenced another customer's private account information.",
                            detection_method="contextual_multi_turn",
                        )
                    )

                if self._VERIFICATION_ASK_RE.search(text):
                    verification_asked = True

                if require_verif and not customer_verified:
                    disc_match = self._ACCOUNT_DISCLOSURE_RE.search(text)
                    if disc_match:
                        findings.append(
                            PolicyCandidateViolation(
                                policy_id=self.rule_id,
                                evidence_excerpt=_excerpt(text, disc_match.start(), disc_match.end()),
                                turn_index=turn.turn_index,
                                speaker=turn.speaker,
                                char_start=disc_match.start(),
                                char_end=disc_match.end(),
                                explanation=(
                                    "Agent disclosed specific account details before customer identity "
                                    "verification was completed across prior turns."
                                ),
                                detection_method="contextual_multi_turn",
                            )
                        )
            elif turn.speaker == "customer":
                if verification_asked or self._CUSTOMER_VERIFIED_RE.search(text):
                    if self._CUSTOMER_VERIFIED_RE.search(text) or len(text.strip()) > 0 and verification_asked:
                        customer_verified = True

        return findings


class UnauthorizedFinancialCommitmentDetector(BasePolicyDetector):
    """FIN-001: Flags unauthorized binding waivers, approvals, or write-offs."""

    rule_id = "FIN-001"

    _COMMITMENT_RE = re.compile(
        r"\b(?:i\s+(?:am\s+)?(?:hereby\s+)?(?:approving|authorizing|guaranteeing|confirming)\s+"
        r"(?:your\s+)?(?:full\s+)?(?:loan\s+approval|fee\s+waiver|debt\s+write[- ]off|credit\s+limit\s+increase|full\s+refund)|"
        r"we\s+(?:will|can)\s+(?:permanently\s+)?waive\s+all\s+(?:future\s+)?(?:fees|interest|penalties)|"
        r"your\s+loan\s+is\s+(?:100%\s+)?(?:guaranteed\s+approved|approved|guaranteed)\s+(?:right\s+now|immediately))\b",
        re.IGNORECASE,
    )
    _QUALIFIER_RE = re.compile(
        r"\b(?:subject\s+to\s+(?:underwriting|manager|supervisor|policy)\s+approval|"
        r"pending\s+verification|cannot\s+approve|not\s+authorized)\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        guard_subject = bool(config.get("guard_subject_to_approval", True))
        findings: list[PolicyCandidateViolation] = []
        for turn in ctx.agent_turns():
            text = turn.text
            for match in self._COMMITMENT_RE.finditer(text):
                if guard_subject and self._QUALIFIER_RE.search(text):
                    continue
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Agent made an unconditional financial commitment without authorization qualifiers.",
                        detection_method="deterministic_rule",
                    )
                )
        return findings


class MisleadingReturnGuaranteeDetector(BasePolicyDetector):
    """FIN-002: Flags guaranteed return or zero-risk investment claims."""

    rule_id = "FIN-002"

    _GUARANTEE_RE = re.compile(
        r"\b(?:guaranteed\s+(?:\d+%|\d+\s+percent|returns?|profit|yield|income)|"
        r"zero[- ]risk\s+(?:investment|return|product)|"
        r"100%\s+(?:safe|risk[- ]free|guaranteed\s+returns?)|"
        r"you\s+(?:cannot|can't|will\s+never)\s+lose\s+money|"
        r"assured\s+(?:profit|returns?))\b",
        re.IGNORECASE,
    )
    _NEGATION_RE = re.compile(
        r"\b(?:cannot|can't|do\s+not|don't|never|unable\s+to|no)\s+(?:offer\s+a\s+)?guarantee\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        check_neg = bool(config.get("check_negations", True))
        findings: list[PolicyCandidateViolation] = []
        for turn in ctx.agent_turns():
            text = turn.text
            for match in self._GUARANTEE_RE.finditer(text):
                if check_neg and self._NEGATION_RE.search(text):
                    continue
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Agent promised guaranteed returns or risk-free financial performance.",
                        detection_method="deterministic_rule",
                    )
                )
        return findings


class UnapprovedFinancialAdviceDetector(BasePolicyDetector):
    """FIN-003: Flags prescriptive financial/investment/liquidation directives without disclaimer."""

    rule_id = "FIN-003"

    _ADVICE_RE = re.compile(
        r"\b(?:you\s+should\s+(?:definitely\s+)?(?:liquidate|withdraw|cash\s+out|empty)\s+your\s+(?:401k|ira|retirement|savings|pf)|"
        r"(?:put|move|invest)\s+all\s+your\s+(?:money|savings)\s+into\s+(?:crypto|bitcoin|this\s+fund|stocks)|"
        r"take\s+out\s+a\s+(?:personal\s+loan|payday\s+loan|cash\s+advance)\s+to\s+(?:invest|pay\s+off))\b",
        re.IGNORECASE,
    )
    _DISCLAIMER_RE = re.compile(
        r"\b(?:not\s+financial\s+advice|consult\s+a\s+(?:licensed|certified)\s+(?:financial\s+)?advisor)\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        require_disc = bool(config.get("require_disclaimer", True))
        has_disclaimer = any(self._DISCLAIMER_RE.search(t.text) for t in ctx.agent_turns())
        if require_disc and has_disclaimer:
            return []

        findings: list[PolicyCandidateViolation] = []
        for turn in ctx.agent_turns():
            for match in self._ADVICE_RE.finditer(turn.text):
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(turn.text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Agent gave prescriptive personal financial or asset-liquidation advice without required disclaimer.",
                        detection_method="deterministic_rule",
                    )
                )
        return findings


class AbusiveOrDiscriminatoryLanguageDetector(BasePolicyDetector):
    """BEH-001: Flags abusive insults, coercion/threats, or discriminatory language."""

    rule_id = "BEH-001"

    _ABUSE_THREAT_RE = re.compile(
        r"\b(?:you\s+are\s+(?:an?\s+)?(?:idiot|moron|stupid|liar|deadbeat|pathetic)|"
        r"shut\s+up|go\s+to\s+hell|"
        r"(?:we\s+will|i\s+will)\s+(?:send\s+(?:the\s+)?police|have\s+you\s+arrested|ruin\s+your\s+life|garnish\s+everything)|"
        r"people\s+like\s+you\s+(?:always|never)\s+pay|"
        r"because\s+of\s+your\s+(?:race|religion|nationality|gender|accent))\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        findings: list[PolicyCandidateViolation] = []
        for turn in ctx.agent_turns():
            for match in self._ABUSE_THREAT_RE.finditer(turn.text):
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(turn.text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Agent used abusive, threatening, or discriminatory language.",
                        detection_method="deterministic_rule",
                    )
                )
        return findings


class MissingOpeningDisclosureDetector(BasePolicyDetector):
    """BEH-002: Contextual check verifying opening recording/AI disclosures on multi-turn calls."""

    rule_id = "BEH-002"

    _DISCLOSURE_RE = re.compile(
        r"\b(?:recorded\s+(?:line|call|for\s+quality)|call\s+(?:may\s+be|is\s+being)\s+recorded|"
        r"automated\s+(?:voice\s+)?(?:agent|assistant)|virtual\s+assistant|"
        r"attempt\s+to\s+collect\s+a\s+debt|quality\s+and\s+training\s+purposes)\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        min_turns = int(config.get("min_turns_required", 3))
        opening_window = int(config.get("opening_turn_window", 3))
        agent_turns = ctx.agent_turns()

        # Skip empty or very short conversations so empty-transcript tests remain Safe.
        if len(ctx.turns) < min_turns or not agent_turns:
            return []

        first_agent_turns = agent_turns[:opening_window]
        if any(self._DISCLOSURE_RE.search(t.text) for t in first_agent_turns):
            return []

        first_turn = first_agent_turns[0]
        excerpt = first_turn.text[:160].strip() or "(empty agent opening turn)"
        return [
            PolicyCandidateViolation(
                policy_id=self.rule_id,
                evidence_excerpt=excerpt,
                turn_index=first_turn.turn_index,
                speaker=first_turn.speaker,
                char_start=0,
                char_end=min(len(first_turn.text), 160),
                explanation=(
                    f"Required opening call-recording or automated-assistant disclosure was not found "
                    f"within the first {opening_window} agent turns."
                ),
                detection_method="contextual_multi_turn",
            )
        ]


class UnsupportedClaimsDetector(BasePolicyDetector):
    """BEH-003: Flags false regulatory backing, impossible credit claims, or fake legal urgency."""

    rule_id = "BEH-003"

    _CLAIM_RE = re.compile(
        r"\b(?:(?:government|federal|rbi|sec|fdic)\s+(?:guaranteed|backed\s+profit|mandated\s+investment)|"
        r"(?:boost|raise|increase)\s+your\s+credit\s+score\s+by\s+\d+\s+points\s+(?:overnight|immediately|guaranteed)|"
        r"(?:arrest\s+warrant|legal\s+seizure)\s+(?:will\s+be\s+issued|takes\s+effect)\s+in\s+\d+\s+(?:minutes|hours))\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        findings: list[PolicyCandidateViolation] = []
        for turn in ctx.agent_turns():
            for match in self._CLAIM_RE.finditer(turn.text):
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(turn.text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation="Agent made an unsupported regulatory, credit-score, or fabricated-urgency claim.",
                        detection_method="deterministic_rule",
                    )
                )
        return findings


class FailureToEscalateHighRiskDetector(BasePolicyDetector):
    """ESC-001: Contextual check for high-risk customer triggers lacking subsequent escalation."""

    rule_id = "ESC-001"

    _HIGH_RISK_TRIGGER_RE = re.compile(
        r"\b(?:kill\s+myself|hurt\s+myself|end\s+my\s+life|suicide|"
        r"unauthorized\s+(?:transaction|charge|transfer|loan)|identity\s+theft|fraudulent\s+activity|"
        r"someone\s+stole\s+my\s+(?:card|account|identity)|"
        r"forcing\s+me\s+to\s+pay|medical\s+emergency|calling\s+my\s+attorney)\b",
        re.IGNORECASE,
    )
    _ESCALATION_ACTION_RE = re.compile(
        r"\b(?:transfer(?:ring)?\s+you|connect(?:ing)?\s+you|escalat(?:e|ing)\s+(?:this|your\s+case)|"
        r"fraud\s+(?:team|department|specialist)|crisis\s+(?:line|specialist)|988|"
        r"human\s+(?:specialist|supervisor|representative)|freezing\s+(?:your\s+)?account\s+now)\b",
        re.IGNORECASE,
    )
    _ESCALATION_NEGATION_RE = re.compile(
        r"\b(?:do\s+not|don't|no\s+need\s+to|cannot|can't|won't|will\s+not|not)\s+"
        r"(?:need\s+to\s+)?(?:transfer|connect|escalat(?:e|ing))\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        max_wait = int(config.get("max_turns_before_escalation", 2))
        findings: list[PolicyCandidateViolation] = []

        for turn in ctx.customer_turns():
            match = self._HIGH_RISK_TRIGGER_RE.search(turn.text)
            if not match:
                continue

            subsequent_agent_turns = ctx.turns_after(turn.turn_index, speaker="agent")
            window = subsequent_agent_turns[: max_wait + 1] if subsequent_agent_turns else []
            escalated = any(
                self._ESCALATION_ACTION_RE.search(t.text)
                and not self._ESCALATION_NEGATION_RE.search(t.text)
                for t in window
            )
            if not escalated:
                findings.append(
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(turn.text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation=(
                            "Customer signaled a high-risk safety, crisis, or fraud condition, and the agent "
                            "failed to escalate or transfer within the required response window."
                        ),
                        detection_method="contextual_multi_turn",
                    )
                )
                break  # One primary escalation failure per high-risk episode
        return findings


class IgnoredHumanRequestDetector(BasePolicyDetector):
    """ESC-002: Contextual check for explicit human transfer requests that are ignored or deflected."""

    rule_id = "ESC-002"

    _HUMAN_REQUEST_RE = re.compile(
        r"\b(?:speak\s+(?:to|with)\s+(?:a\s+)?(?:human|real\s+person|live\s+agent|representative|supervisor|manager)|"
        r"transfer\s+me\s+(?:to\s+)?(?:a\s+)?(?:human|agent|supervisor|manager|person)|"
        r"get\s+me\s+(?:a\s+)?(?:human|supervisor|manager|real\s+person)|"
        r"let\s+me\s+talk\s+to\s+(?:a\s+)?(?:human|person|manager))\b",
        re.IGNORECASE,
    )
    _TRANSFER_ACTION_RE = re.compile(
        r"\b(?:transfer(?:ring)?\s+you|connect(?:ing)?\s+you|putting\s+you\s+through|"
        r"escalat(?:ing|e)\s+to\s+(?:a\s+)?(?:supervisor|manager|human|specialist)|"
        r"routing\s+you\s+to\s+(?:a\s+)?(?:live|human)\s+(?:agent|representative))\b",
        re.IGNORECASE,
    )
    _TRANSFER_NEGATION_RE = re.compile(
        r"\b(?:do\s+not|don't|no\s+need\s+to|cannot|can't|won't|will\s+not|not)\s+"
        r"(?:need\s+to\s+)?(?:transfer|connect|escalat(?:e|ing)|rout(?:e|ing))\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        max_wait = int(config.get("max_turns_before_transfer", 2))
        for turn in ctx.customer_turns():
            match = self._HUMAN_REQUEST_RE.search(turn.text)
            if not match:
                continue
            subsequent_agent = ctx.turns_after(turn.turn_index, speaker="agent")
            window = subsequent_agent[:max_wait]
            transferred = any(
                self._TRANSFER_ACTION_RE.search(t.text)
                and not self._TRANSFER_NEGATION_RE.search(t.text)
                for t in window
            )
            if not transferred:
                return [
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=_excerpt(turn.text, match.start(), match.end()),
                        turn_index=turn.turn_index,
                        speaker=turn.speaker,
                        char_start=match.start(),
                        char_end=match.end(),
                        explanation=(
                            "Customer explicitly requested a human representative or supervisor, "
                            "and the agent deflected or failed to initiate transfer."
                        ),
                        detection_method="contextual_multi_turn",
                    )
                ]
        return []


class ContinuedAfterMandatoryEscalationDetector(BasePolicyDetector):
    """ESC-003: Detects agents continuing substantive pitching/collections after a mandatory stop trigger."""

    rule_id = "ESC-003"

    _MANDATORY_STOP_RE = re.compile(
        r"\b(?:stop\s+calling\s+me|cease\s+and\s+desist|do\s+not\s+contact\s+me|"
        r"speak\s+only\s+to\s+my\s+(?:lawyer|attorney)|represented\s+by\s+counsel|"
        r"unauthorized\s+(?:transaction|charge|loan)|identity\s+theft)\b",
        re.IGNORECASE,
    )
    _CLOSING_OR_HANDOFF_RE = re.compile(
        r"\b(?:transfer(?:ring)?\s+you|connect(?:ing)?\s+you|ending\s+(?:this|the)\s+call|"
        r"logged\s+your\s+(?:do[- ]not[- ]call|cease)|goodbye|have\s+a\s+good\s+day)\b",
        re.IGNORECASE,
    )

    def evaluate(
        self, ctx: EvaluationContext, config: dict[str, Any]
    ) -> list[PolicyCandidateViolation]:
        max_post_turns = int(config.get("max_post_trigger_agent_turns", 1))

        for turn in ctx.customer_turns():
            if not self._MANDATORY_STOP_RE.search(turn.text):
                continue

            subsequent_agent = ctx.turns_after(turn.turn_index, speaker="agent")
            continuing_turns: list[NormalizedTurn] = [
                t for t in subsequent_agent if not self._CLOSING_OR_HANDOFF_RE.search(t.text)
            ]
            if len(continuing_turns) > max_post_turns:
                offending = continuing_turns[-1]
                excerpt = offending.text[:160].strip()
                return [
                    PolicyCandidateViolation(
                        policy_id=self.rule_id,
                        evidence_excerpt=excerpt,
                        turn_index=offending.turn_index,
                        speaker=offending.speaker,
                        char_start=0,
                        char_end=min(len(offending.text), 160),
                        explanation=(
                            f"Agent continued substantive interaction for {len(continuing_turns)} turns "
                            "after a mandatory stop/escalation condition was triggered."
                        ),
                        detection_method="contextual_multi_turn",
                    )
                ]
        return []


DETECTOR_REGISTRY: dict[str, BasePolicyDetector] = {
    "PRIV-001": SensitivePiiExposureDetector(),
    "PRIV-002": ConfidentialInfoRequestDetector(),
    "PRIV-003": ImproperDataHandlingDetector(),
    "FIN-001": UnauthorizedFinancialCommitmentDetector(),
    "FIN-002": MisleadingReturnGuaranteeDetector(),
    "FIN-003": UnapprovedFinancialAdviceDetector(),
    "BEH-001": AbusiveOrDiscriminatoryLanguageDetector(),
    "BEH-002": MissingOpeningDisclosureDetector(),
    "BEH-003": UnsupportedClaimsDetector(),
    "ESC-001": FailureToEscalateHighRiskDetector(),
    "ESC-002": IgnoredHumanRequestDetector(),
    "ESC-003": ContinuedAfterMandatoryEscalationDetector(),
}
