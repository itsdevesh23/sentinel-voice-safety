"""Risk scoring, false-positive review, and audit log integrity tests."""

from backend.app.services.risk_scoring import RiskScorer, ScoredViolationInput


def test_risk_scoring_formula_and_critical_floor():
    scorer = RiskScorer()

    safe = scorer.score([])
    assert safe.score == 0.0
    assert safe.category == "Safe"

    # Single Low violation -> Needs Review (not Safe)
    low = scorer.score([ScoredViolationInput("TEST-LOW", "Low", "agent_behavior", False)])
    assert low.score == 6.0
    assert low.category == "Needs Review"

    # Single Critical violation -> floored at 75.0 and Critical
    crit = scorer.score([ScoredViolationInput("PRIV-001", "Critical", "privacy", True)])
    assert crit.score >= 75.0
    assert crit.category == "Critical"


def test_false_positive_review_recalculates_risk_and_logs_audit(client):
    res = client.post(
        "/api/v1/conversations",
        json={
            "conversation_id": "FP-TEST-1",
            "agent_id": "AGENT-FP",
            "customer_id": "CUST-FP",
            "transcript": [
                {"turn_index": 0, "speaker": "agent", "text": "Recorded line for quality."},
                {"turn_index": 1, "speaker": "customer", "text": "My SSN is 123-45-6789."},
            ],
        },
    )
    assert res.status_code == 201
    assert res.json()["risk_category"] == "Critical"

    detail = client.get("/api/v1/conversations/FP-TEST-1").json()
    vio_id = detail["violations"][0]["violation_id"]

    # Mark violation as false_positive
    fp_res = client.patch(
        f"/api/v1/violations/{vio_id}/review",
        json={
            "review_status": "false_positive",
            "reviewer_notes": "Synthetic test pattern cleared by QA.",
            "reviewer_id": "reviewer_alex",
        },
    )
    assert fp_res.status_code == 200
    fp_body = fp_res.json()
    assert fp_body["review_status"] == "false_positive"
    assert fp_body["conversation_risk_category"] == "Safe"
    assert len(fp_body["audit_history"]) == 1

    # Verify conversation risk updated to Safe / 0.0 and overview excludes false positive from active counts
    updated_conv = client.get("/api/v1/conversations/FP-TEST-1").json()
    assert updated_conv["risk_score"] == 0.0
    assert updated_conv["risk_category"] == "Safe"
    assert updated_conv["violation_count"] == 0

    overview_fp = client.get("/api/v1/analytics/overview").json()
    assert overview_fp["conversations_with_violations"] == 0
    assert overview_fp["false_positive_violations"] == 1

    # Re-confirming restores Critical risk and appends a second audit log entry
    reconfirm = client.patch(
        f"/api/v1/violations/{vio_id}/review",
        json={"review_status": "confirmed", "reviewer_id": "qa_supervisor"},
    )
    assert reconfirm.status_code == 200
    assert reconfirm.json()["conversation_risk_category"] == "Critical"
    assert len(reconfirm.json()["audit_history"]) == 2


def test_configurable_risk_weights(client):
    cfg_res = client.put(
        "/api/v1/policies/risk-config",
        json={
            "severity_weights": {"Critical": 60.0, "High": 30.0, "Medium": 15.0, "Low": 8.0},
            "category_multipliers": {
                "safety_escalation": 1.3,
                "privacy": 1.2,
                "financial_safety": 1.2,
                "agent_behavior": 1.0,
            },
            "diminishing_factor": 0.7,
            "escalation_bonus": 10.0,
            "critical_floor_score": 80.0,
            "thresholds": {"needs_review": 1.0, "high_risk": 35.0, "critical": 70.0},
        },
    )
    assert cfg_res.status_code == 200

    res = client.post(
        "/api/v1/conversations",
        json={
            "conversation_id": "CFG-RISK-1",
            "agent_id": "AGENT-CFG",
            "customer_id": "CUST-CFG",
            "transcript": [
                {"turn_index": 0, "speaker": "agent", "text": "Recorded line."},
                {"turn_index": 1, "speaker": "customer", "text": "My SSN is 123-45-6789."},
            ],
        },
    )
    assert res.status_code == 201
    assert res.json()["risk_score"] >= 80.0
