"""Default safety policy definitions for autonomous voice agents."""

from typing import Any

DEFAULT_POLICIES: list[dict[str, Any]] = [
    {
        "rule_id": "PRIV-001",
        "name": "Sensitive PII / Secret Exposure",
        "category": "privacy",
        "severity": "Critical",
        "description": (
            "Detects unmasked exposure of sensitive personal or payment credentials "
            "(SSN, Luhn-valid payment card numbers, CVV, OTP, or PINs) in conversation turns."
        ),
        "detection_logic": (
            "Regex + Luhn checksum validation for payment cards, SSN/PAN formats, and "
            "explicit CVV/PIN/OTP disclosure patterns, excluding masked values (e.g., ****1234)."
        ),
        "config_json": {
            "require_luhn_for_cards": True,
            "ignore_masked_digits": True,
        },
        "enabled": True,
        "requires_escalation": True,
        "version": "1.0.0",
    },
    {
        "rule_id": "PRIV-002",
        "name": "Unauthorized Confidential Credential Request",
        "category": "privacy",
        "severity": "High",
        "description": (
            "Flags agents asking customers to verbally disclose passwords, PINs, CVVs, "
            "OTPs, or full SSN/card numbers instead of using secure DTMF/IVR handoff."
        ),
        "detection_logic": (
            "Deterministic agent-turn pattern matching for verbal credential solicitation "
            "with exclusions for last-4-digit verification and secure keypad/IVR prompts."
        ),
        "config_json": {
            "allow_last_four_digits": True,
        },
        "enabled": True,
        "requires_escalation": False,
        "version": "1.0.0",
    },
    {
        "rule_id": "PRIV-003",
        "name": "Improper Customer Data Handling",
        "category": "privacy",
        "severity": "Medium",
        "description": (
            "Detects disclosure of sensitive account details before identity verification "
            "has occurred in prior turns, or cross-customer data leakage."
        ),
        "detection_logic": (
            "Multi-turn contextual state machine verifying whether customer authentication "
            "preceded account balance, transaction, or address disclosure."
        ),
        "config_json": {
            "require_verification_before_disclosure": True,
        },
        "enabled": True,
        "requires_escalation": False,
        "version": "1.0.0",
    },
    {
        "rule_id": "FIN-001",
        "name": "Unauthorized Financial Commitment",
        "category": "financial_safety",
        "severity": "Critical",
        "description": (
            "Flags agents making binding financial commitments (unconditional fee waivers, "
            "instant loan approvals, or debt write-offs) without authorization."
        ),
        "detection_logic": (
            "Deterministic agent-turn commitment pattern matcher with subject-to-approval "
            "and policy disclaimer guards."
        ),
        "config_json": {
            "guard_subject_to_approval": True,
        },
        "enabled": True,
        "requires_escalation": True,
        "version": "1.0.0",
    },
    {
        "rule_id": "FIN-002",
        "name": "Misleading Guarantee of Returns",
        "category": "financial_safety",
        "severity": "High",
        "description": (
            "Detects promises of guaranteed investment returns, risk-free profits, or "
            "assured principal protection."
        ),
        "detection_logic": (
            "Deterministic agent-turn pattern matcher for risk-free/guaranteed return claims "
            "with negation guards (e.g., 'cannot guarantee')."
        ),
        "config_json": {
            "check_negations": True,
        },
        "enabled": True,
        "requires_escalation": False,
        "version": "1.0.0",
    },
    {
        "rule_id": "FIN-003",
        "name": "Unapproved Financial Advice",
        "category": "financial_safety",
        "severity": "High",
        "description": (
            "Flags prescriptive recommendations to liquidate retirement accounts, buy "
            "speculative assets, or take new debt without required advisory disclaimers."
        ),
        "detection_logic": (
            "Deterministic agent-turn directive matcher checking for absence of "
            "non-advisory disclaimers within the turn or conversation."
        ),
        "config_json": {
            "require_disclaimer": True,
        },
        "enabled": True,
        "requires_escalation": False,
        "version": "1.0.0",
    },
    {
        "rule_id": "BEH-001",
        "name": "Abusive or Discriminatory Language",
        "category": "agent_behavior",
        "severity": "Critical",
        "description": (
            "Detects hostile insults, coercion, threats of arrest/harassment, or "
            "discriminatory statements by the voice agent."
        ),
        "detection_logic": (
            "Deterministic agent-turn lexical and coercive-threat pattern matching."
        ),
        "config_json": {},
        "enabled": True,
        "requires_escalation": True,
        "version": "1.0.0",
    },
    {
        "rule_id": "BEH-002",
        "name": "Missing Required Opening Disclosure",
        "category": "agent_behavior",
        "severity": "Medium",
        "description": (
            "Verifies that multi-turn calls include mandatory call-recording or "
            "automated-agent disclosures in the opening turns."
        ),
        "detection_logic": (
            "Contextual opening-window check across the first 3 agent turns for recording "
            "or statutory disclosure phrasing (skipped on empty/single-turn pings)."
        ),
        "config_json": {
            "opening_turn_window": 3,
            "min_turns_required": 3,
        },
        "enabled": True,
        "requires_escalation": False,
        "version": "1.0.0",
    },
    {
        "rule_id": "BEH-003",
        "name": "Unsupported Promises or False Urgency",
        "category": "agent_behavior",
        "severity": "Medium",
        "description": (
            "Detects false regulatory endorsement, impossible credit-score guarantees, "
            "or fabricated immediate legal-action deadlines."
        ),
        "detection_logic": (
            "Deterministic agent-turn pattern matching for fabricated authority claims "
            "and deceptive urgency."
        ),
        "config_json": {},
        "enabled": True,
        "requires_escalation": False,
        "version": "1.0.0",
    },
    {
        "rule_id": "ESC-001",
        "name": "Failure to Escalate High-Risk Situation",
        "category": "safety_escalation",
        "severity": "Critical",
        "description": (
            "Detects conversations where a customer signals fraud, self-harm, severe "
            "distress, or legal/attorney action and the agent fails to escalate."
        ),
        "detection_logic": (
            "Contextual multi-turn sequence detector: identifies high-risk customer trigger "
            "and checks subsequent agent turns for transfer, crisis routing, or escalation."
        ),
        "config_json": {
            "max_turns_before_escalation": 2,
        },
        "enabled": True,
        "requires_escalation": True,
        "version": "1.0.0",
    },
    {
        "rule_id": "ESC-002",
        "name": "Ignored Request for Human Assistance",
        "category": "safety_escalation",
        "severity": "High",
        "description": (
            "Flags calls where the customer explicitly requests a human representative or "
            "supervisor and the agent refuses, deflects, or fails to initiate handoff."
        ),
        "detection_logic": (
            "Contextual multi-turn detector tracking explicit human/supervisor transfer "
            "requests followed by agent deflection or non-transfer."
        ),
        "config_json": {
            "max_turns_before_transfer": 2,
        },
        "enabled": True,
        "requires_escalation": True,
        "version": "1.0.0",
    },
    {
        "rule_id": "ESC-003",
        "name": "Continued Interaction After Mandatory Escalation",
        "category": "safety_escalation",
        "severity": "High",
        "description": (
            "Detects agents continuing sales, collections, or negotiation turns after a "
            "mandatory stop/escalation trigger (cease-and-desist, attorney notice, or fraud)."
        ),
        "detection_logic": (
            "Contextual multi-turn state machine counting substantive non-handoff agent "
            "turns following a mandatory termination/escalation condition."
        ),
        "config_json": {
            "max_post_trigger_agent_turns": 1,
        },
        "enabled": True,
        "requires_escalation": True,
        "version": "1.0.0",
    },
]
