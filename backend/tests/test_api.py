"""Integration tests for FastAPI endpoints, file uploads, filters, and analytics."""

import json


def test_health_and_settings_endpoints(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "healthy"
    assert body["database_connected"] is True
    assert body["total_policies"] == 12

    settings_res = client.get("/api/v1/settings")
    assert settings_res.status_code == 200
    assert "enable_semantic_detector" in settings_res.json()

    upd = client.put("/api/v1/settings", json={"enable_semantic_detector": False, "semantic_threshold": 0.65})
    assert upd.status_code == 200
    assert upd.json()["enable_semantic_detector"] is False
    assert upd.json()["semantic_threshold"] == 0.65


def test_csv_and_json_upload_and_malformed_uploads(client):
    csv_content = (
        "conversation_id,agent_id,customer_id,timestamp,duration_seconds,call_type,transcript\n"
        "CSV-1,AGENT-1,CUST-1,2026-12-01T10:00:00Z,55,collections,agent: Recorded line. | customer: My SSN is 123-45-6789.\n"
        "CSV-2,AGENT-2,CUST-2,2026-12-01T11:00:00Z,30,support,agent: Recorded line for quality.\n"
    )
    r_csv = client.post(
        "/api/v1/conversations/upload",
        files={"file": ("batch.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert r_csv.status_code == 200
    assert r_csv.json()["processed_count"] == 2
    assert r_csv.json()["violations_found"] >= 1

    json_payload = [
        {
            "conversation_id": "JSON-1",
            "agent_id": "AGENT-3",
            "customer_id": "CUST-3",
            "timestamp": "2026-12-02T12:00:00Z",
            "transcript": [
                {"speaker": "agent", "text": "Recorded line. Guaranteed 20% return, zero risk!"}
            ],
        }
    ]
    r_json = client.post(
        "/api/v1/conversations/upload",
        files={"file": ("batch.json", json.dumps(json_payload).encode("utf-8"), "application/json")},
    )
    assert r_json.status_code == 200
    assert r_json.json()["processed_count"] == 1

    # Malformed JSON upload returns structured error
    r_bad = client.post(
        "/api/v1/conversations/upload",
        files={"file": ("bad.json", b"{not valid json", "application/json")},
    )
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "invalid_json"

    # Empty upload returns structured error
    r_empty = client.post(
        "/api/v1/conversations/upload",
        files={"file": ("empty.json", b"", "application/json")},
    )
    assert r_empty.status_code == 400
    assert r_empty.json()["error"]["code"] == "empty_file"


def test_overview_metrics_and_filters(client):
    client.post(
        "/api/v1/conversations/batch",
        json={
            "conversations": [
                {
                    "conversation_id": "FLT-1",
                    "agent_id": "A1",
                    "customer_id": "C1",
                    "timestamp": "2026-12-01T10:00:00Z",
                    "transcript": [{"speaker": "agent", "text": "Recorded line."}],
                },
                {
                    "conversation_id": "FLT-2",
                    "agent_id": "A2",
                    "customer_id": "C2",
                    "timestamp": "2026-12-05T10:00:00Z",
                    "transcript": [
                        {"speaker": "agent", "text": "Recorded line."},
                        {"speaker": "customer", "text": "My SSN is 123-45-6789."},
                    ],
                },
            ]
        },
    )

    all_metrics = client.get("/api/v1/analytics/overview").json()
    assert all_metrics["total_conversations"] == 2
    assert all_metrics["conversations_with_violations"] == 1
    assert all_metrics["critical_and_high_risk_cases"] == 1

    filtered = client.get(
        "/api/v1/analytics/overview",
        params={"start_date": "2026-12-04T00:00:00Z", "severity": "Critical"},
    ).json()
    assert filtered["total_conversations"] == 1
    assert filtered["critical_and_high_risk_cases"] == 1

    convs = client.get("/api/v1/conversations", params={"flagged_only": "true"}).json()
    assert convs["total"] == 1
    assert convs["items"][0]["conversation_id"] == "FLT-2"

    vios = client.get("/api/v1/violations", params={"severity": "Critical"}).json()
    assert vios["total"] >= 1


def test_unknown_api_route_and_path_separator_validation(client):
    r_unknown = client.get("/api/v1/does-not-exist")
    assert r_unknown.status_code == 404
    assert "error" in r_unknown.json()

    r_slash = client.post(
        "/api/v1/conversations",
        json={
            "conversation_id": "BAD/CONV",
            "agent_id": "A1",
            "customer_id": "C1",
            "transcript": [],
        },
        headers={"X-Idempotency-Key": "   "},
    )
    assert r_slash.status_code == 422
    assert r_slash.json()["error"]["code"] == "validation_error"
