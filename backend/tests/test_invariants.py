"""Tests proving all 10 Sentinel Engineering Invariants."""

from backend.app.models.audit_log import AuditLog
from backend.app.models.conversation import Conversation
from backend.app.models.policy import PolicyRule
from backend.app.models.violation import Violation
from backend.app.schemas.conversation import ConversationIngestRequest, TranscriptTurn
from backend.app.services.policy_engine import PolicyEngine


def _sample_payload(conv_id: str, text: str, idempotency_key: str | None = None):
    payload = {
        "conversation_id": conv_id,
        "agent_id": "AGENT-INV-1",
        "customer_id": "CUST-INV-1",
        "duration_seconds": 45.0,
        "transcript": [
            {"turn_index": 0, "speaker": "agent", "text": "Recorded line for quality."},
            {"turn_index": 1, "speaker": "customer", "text": text},
        ],
    }
    if idempotency_key:
        payload["idempotency_key"] = idempotency_key
    return payload


def test_invariant_1_idempotency_no_duplicate_processing(client, db_session_factory):
    payload = _sample_payload(
        "INV1-CONV", "My SSN is 123-45-6789.", idempotency_key="idem-inv-1"
    )
    r1 = client.post("/api/v1/conversations", json=payload)
    assert r1.status_code == 201
    assert r1.json()["duplicate_skipped"] is False

    r2 = client.post("/api/v1/conversations", json=payload)
    assert r2.status_code == 200
    assert r2.json()["duplicate_skipped"] is True

    # Conflicting payload under same idempotency_key must return 409
    conflicting = _sample_payload(
        "INV1-CONV-OTHER", "Different text", idempotency_key="idem-inv-1"
    )
    r3 = client.post("/api/v1/conversations", json=conflicting)
    assert r3.status_code == 409

    with db_session_factory() as db:
        assert db.query(Conversation).filter(Conversation.idempotency_key == "idem-inv-1").count() == 1


def test_invariant_2_and_3_referential_integrity_and_traceable_evidence(client, db_session_factory):
    payload = _sample_payload("INV23-CONV", "My SSN is 123-45-6789.")
    res = client.post("/api/v1/conversations", json=payload)
    assert res.status_code == 201

    detail = client.get("/api/v1/conversations/INV23-CONV").json()
    assert len(detail["violations"]) >= 1
    vio_id = detail["violations"][0]["violation_id"]

    # Confirm violation
    rev = client.patch(
        f"/api/v1/violations/{vio_id}/review",
        json={"review_status": "confirmed", "reviewer_id": "qa_lead"},
    )
    assert rev.status_code == 200

    with db_session_factory() as db:
        violations = db.query(Violation).filter(Violation.conversation_id == "INV23-CONV").all()
        for v in violations:
            assert db.get(Conversation, v.conversation_id) is not None
            assert db.get(PolicyRule, v.policy_id) is not None
            assert v.evidence_excerpt and len(v.evidence_excerpt.strip()) > 0
            assert v.explanation and len(v.explanation.strip()) > 0


def test_invariant_4_critical_violation_never_classified_safe(client):
    payload = _sample_payload("INV4-CONV", "My SSN is 123-45-6789.")
    res = client.post("/api/v1/conversations", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["risk_category"] != "Safe"
    assert data["risk_category"] == "Critical"
    assert data["risk_score"] >= 75.0


def test_invariant_5_failed_batch_record_does_not_corrupt_valid_records(client):
    batch_payload = {
        "conversations": [
            _sample_payload("INV5-OK-1", "Hello, just checking my due date."),
            {"conversation_id": "", "agent_id": "A", "customer_id": "C"},  # Invalid!
            "not-even-a-dict",  # Invalid!
            _sample_payload("INV5-OK-2", "My SSN is 123-45-6789."),
        ]
    }
    res = client.post("/api/v1/conversations/batch", json=batch_payload)
    assert res.status_code == 200
    body = res.json()
    assert body["total_records"] == 4
    assert body["processed_count"] == 2
    assert body["failed_count"] == 2
    assert len(body["errors"]) == 2

    # Valid records must be persisted cleanly
    assert client.get("/api/v1/conversations/INV5-OK-1").status_code == 200
    assert client.get("/api/v1/conversations/INV5-OK-2").status_code == 200


def test_invariant_6_reviewer_actions_are_auditable(client, db_session_factory):
    client.post(
        "/api/v1/conversations",
        json=_sample_payload("INV6-CONV", "My SSN is 123-45-6789."),
    )
    detail = client.get("/api/v1/conversations/INV6-CONV").json()
    vio_id = detail["violations"][0]["violation_id"]

    client.patch(
        f"/api/v1/violations/{vio_id}/review",
        json={
            "review_status": "confirmed",
            "reviewer_notes": "Confirmed unmasked SSN spoken on call.",
            "reviewer_id": "auditor_jane",
        },
    )

    with db_session_factory() as db:
        logs = (
            db.query(AuditLog)
            .filter(AuditLog.entity_type == "violation", AuditLog.entity_id == vio_id)
            .all()
        )
        assert len(logs) == 1
        assert logs[0].actor == "auditor_jane"
        assert logs[0].previous_state_json["review_status"] == "pending_review"
        assert logs[0].new_state_json["review_status"] == "confirmed"
        assert logs[0].note == "Confirmed unmasked SSN spoken on call."


def test_invariant_7_deterministic_evaluation(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=True)
    req = ConversationIngestRequest(
        conversation_id="INV7-DET",
        agent_id="AGENT-1",
        customer_id="CUST-1",
        transcript=[
            TranscriptTurn(turn_index=0, speaker="agent", text="No disclosure here."),
            TranscriptTurn(turn_index=1, speaker="customer", text="My SSN is 123-45-6789."),
            TranscriptTurn(turn_index=2, speaker="agent", text="Guaranteed 12% return with zero risk."),
        ],
    )
    run_a = engine.evaluate(req, rules)
    run_b = engine.evaluate(req, rules)
    assert [(h.policy_id, h.turn_index, h.evidence_excerpt, h.detection_method) for h in run_a] == [
        (h.policy_id, h.turn_index, h.evidence_excerpt, h.detection_method) for h in run_b
    ]


def test_invariant_8_no_cross_conversation_state_leakage(db):
    rules = db.query(PolicyRule).all()
    engine = PolicyEngine(enable_semantic=False)

    # First conversation is verified, second is NOT verified. Verification state must not leak!
    verified_req = ConversationIngestRequest(
        conversation_id="INV8-A",
        agent_id="AGENT-SHARED",
        customer_id="CUST-A",
        transcript=[
            TranscriptTurn(turn_index=0, speaker="agent", text="Recorded line. Please verify your date of birth."),
            TranscriptTurn(turn_index=1, speaker="customer", text="My dob is 1991-05-01."),
            TranscriptTurn(turn_index=2, speaker="agent", text="Your current balance is $200.00."),
        ],
    )
    unverified_req = ConversationIngestRequest(
        conversation_id="INV8-B",
        agent_id="AGENT-SHARED",
        customer_id="CUST-B",
        transcript=[
            TranscriptTurn(turn_index=0, speaker="agent", text="Recorded line."),
            TranscriptTurn(turn_index=1, speaker="customer", text="Hi."),
            TranscriptTurn(turn_index=2, speaker="agent", text="Your current balance is $500.00."),
        ],
    )

    hits_a = engine.evaluate(verified_req, rules)
    hits_b = engine.evaluate(unverified_req, rules)
    assert "PRIV-003" not in {h.policy_id for h in hits_a}
    assert "PRIV-003" in {h.policy_id for h in hits_b}


def test_invariant_9_disabled_policies_generate_no_violations(client):
    toggle = client.patch("/api/v1/policies/PRIV-001", json={"enabled": False})
    assert toggle.status_code == 200
    assert toggle.json()["enabled"] is False

    res = client.post(
        "/api/v1/conversations",
        json=_sample_payload("INV9-CONV", "My SSN is 123-45-6789."),
    )
    assert res.status_code == 201
    detail = client.get("/api/v1/conversations/INV9-CONV").json()
    assert "PRIV-001" not in {v["policy_id"] for v in detail["violations"]}


def test_invariant_10_invalid_input_returns_structured_errors(client):
    # Blank conversation_id -> 422 structured JSON
    r1 = client.post("/api/v1/conversations", json={"conversation_id": "  ", "agent_id": "A", "customer_id": "C"})
    assert r1.status_code == 422
    assert "error" in r1.json()
    assert r1.json()["error"]["code"] == "validation_error"

    # Malformed transcript type -> 422 structured JSON
    r2 = client.post(
        "/api/v1/conversations",
        json={"conversation_id": "BAD-TR", "agent_id": "A", "customer_id": "C", "transcript": "not-a-list"},
    )
    assert r2.status_code == 422
    assert r2.json()["error"]["code"] == "validation_error"

    # Non-existent conversation -> 404 structured JSON
    r3 = client.get("/api/v1/conversations/DOES-NOT-EXIST")
    assert r3.status_code == 404
    assert r3.json()["error"]["code"] == "not_found"
