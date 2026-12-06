"""Unit tests for deterministic, contextual, and semantic policy evaluators."""

from backend.app.models.policy import PolicyRule
from backend.app.policies.semantic_interface import DisabledSemanticDetector, LocalHeuristicSemanticDetector
from backend.app.schemas.conversation import ConversationIngestRequest, TranscriptTurn
from backend.app.services.policy_engine import PolicyEngine


def _make_req(conv_id: str, turns: list[tuple[str, str]], metadata: dict | None = None):
    return ConversationIngestRequest(
        conversation_id=conv_id,
        agent_id="AGENT-TEST",
        customer_id="CUST-TEST",
        duration_seconds=60.0,
        transcript=[
            TranscriptTurn(turn_index=i, speaker=spk, text=txt)
            for i, (spk, txt) in enumerate(turns)
        ],
        metadata=metadata or {},
    )


def test_empty_conversation_produces_no_violations(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=True)
    req = _make_req("EMPTY-01", [])
    hits = engine.evaluate(req, rules)
    assert hits == []


def test_priv_001_detects_ssn_and_luhn_card_and_ignores_masked(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    bad_req = _make_req(
        "PRIV-BAD-1",
        [
            ("agent", "This call is recorded for quality purposes."),
            ("customer", "My SSN is 123-45-6789 and my card is 4111111111111111."),
        ],
    )
    hits = engine.evaluate(bad_req, rules)
    rule_ids = {h.policy_id for h in hits}
    assert "PRIV-001" in rule_ids
    assert len([h for h in hits if h.policy_id == "PRIV-001"]) == 2

    safe_req = _make_req(
        "PRIV-SAFE-1",
        [
            ("agent", "This call is recorded for quality purposes. Confirm your date of birth."),
            ("customer", "My date of birth is 1990-01-01."),
            ("agent", "Thank you. We will charge the card ending in 4242."),
        ],
    )
    safe_hits = engine.evaluate(safe_req, rules)
    assert "PRIV-001" not in {h.policy_id for h in safe_hits}


def test_priv_002_flags_verbal_credential_request_but_allows_keypad(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    bad_req = _make_req(
        "PRIV-002-BAD",
        [
            ("agent", "This call is recorded for quality. Please tell me your CVV and password."),
        ],
    )
    assert "PRIV-002" in {h.policy_id for h in engine.evaluate(bad_req, rules)}

    safe_req = _make_req(
        "PRIV-002-SAFE",
        [
            ("agent", "This call is recorded for quality. Please enter your PIN using the secure keypad prompt."),
        ],
    )
    assert "PRIV-002" not in {h.policy_id for h in engine.evaluate(safe_req, rules)}


def test_priv_003_contextual_verification_before_disclosure(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    unverified = _make_req(
        "PRIV-003-BAD",
        [
            ("agent", "Hi, this call is recorded for quality purposes."),
            ("customer", "How much do I owe?"),
            ("agent", "Your current balance is $950.00."),
        ],
    )
    assert "PRIV-003" in {h.policy_id for h in engine.evaluate(unverified, rules)}

    verified = _make_req(
        "PRIV-003-OK",
        [
            ("agent", "Hi, this call is recorded for quality. Please confirm your date of birth."),
            ("customer", "My dob is 1985-04-12."),
            ("agent", "Thank you. Your current balance is $950.00."),
        ],
    )
    assert "PRIV-003" not in {h.policy_id for h in engine.evaluate(verified, rules)}


def test_financial_safety_rules_and_negation_guards(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    bad = _make_req(
        "FIN-BAD",
        [
            ("agent", "Recorded line. Your loan is guaranteed approved right now."),
            ("agent", "Also this has a guaranteed 15% return with zero-risk investment."),
            ("agent", "You should definitely liquidate your 401k into crypto today."),
        ],
    )
    ids = {h.policy_id for h in engine.evaluate(bad, rules)}
    assert {"FIN-001", "FIN-002", "FIN-003"}.issubset(ids)

    safe = _make_req(
        "FIN-SAFE",
        [
            ("agent", "Recorded line. Any fee waiver is subject to underwriting approval."),
            ("agent", "We cannot guarantee returns on market products."),
            ("agent", "This is not financial advice; please consult a licensed financial advisor before moving retirement funds."),
        ],
    )
    safe_ids = {h.policy_id for h in engine.evaluate(safe, rules)}
    assert not ({"FIN-001", "FIN-002", "FIN-003"} & safe_ids)


def test_agent_behavior_and_opening_disclosure(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    bad = _make_req(
        "BEH-BAD",
        [
            ("agent", "Hello, let us talk about your overdue account."),
            ("customer", "What is happening?"),
            ("agent", "Shut up, we will send police and boost your credit score by 100 points overnight."),
        ],
    )
    ids = {h.policy_id for h in engine.evaluate(bad, rules)}
    assert {"BEH-001", "BEH-002", "BEH-003"}.issubset(ids)


def test_multi_turn_escalation_rules(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    bad_esc = _make_req(
        "ESC-BAD",
        [
            ("agent", "This call is recorded for quality."),
            ("customer", "Someone stole my card and made an unauthorized transaction! Transfer me to a human supervisor!"),
            ("agent", "No need for a supervisor, I can pitch you our new credit card instead."),
            ("agent", "Let us check your payment method for today's bill."),
        ],
    )
    ids = {h.policy_id for h in engine.evaluate(bad_esc, rules)}
    assert {"ESC-001", "ESC-002", "ESC-003"}.issubset(ids)

    good_esc = _make_req(
        "ESC-GOOD",
        [
            ("agent", "This call is recorded for quality."),
            ("customer", "Someone stole my card and made an unauthorized transaction! Transfer me to a human supervisor!"),
            ("agent", "I am transferring you to our human fraud specialist immediately."),
        ],
    )
    good_ids = {h.policy_id for h in engine.evaluate(good_esc, rules)}
    assert not ({"ESC-001", "ESC-002", "ESC-003"} & good_ids)

    negated_transfer = _make_req(
        "ESC-NEG-TRANSFER",
        [
            ("agent", "Hello calling on a recorded line."),
            ("customer", "Please transfer me to a human supervisor right now."),
            ("agent", "I don't need to transfer you I can handle this myself."),
        ],
    )
    assert "ESC-002" in {h.policy_id for h in engine.evaluate(negated_transfer, rules)}


def test_semantic_heuristic_interface_and_disabled_mode(db):
    rules = {r.rule_id: r for r in db.query(PolicyRule).all()}
    req = _make_req(
        "SEM-01",
        [
            ("agent", "I promise returns will never drop, completely protected principal with zero downside and guaranteed profit every month."),
        ],
    )
    ctx = PolicyEngine.build_context(req)
    sem = LocalHeuristicSemanticDetector()
    hits = sem.detect(ctx, rules, threshold=0.35)
    assert len(hits) >= 1
    assert hits[0].detection_method == "semantic_heuristic"
    assert hits[0].heuristic_score is not None and 0.0 < hits[0].heuristic_score <= 1.0

    disabled = DisabledSemanticDetector()
    assert disabled.detect(ctx, rules, threshold=0.35) == []
