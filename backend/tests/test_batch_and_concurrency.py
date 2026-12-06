"""Concurrency and batch isolation tests."""

from concurrent.futures import ThreadPoolExecutor

from backend.app.models.conversation import Conversation
from backend.app.schemas.conversation import ConversationIngestRequest, TranscriptTurn
from backend.app.services.ingestion import ingest_conversation


def test_concurrent_distinct_and_duplicate_ingestion(db_session_factory):
    """Run parallel threads ingesting distinct and colliding idempotency keys against SQLite WAL."""

    def worker(idx: int):
        # Threads 0..4 share the SAME idempotency key to test race-condition idempotency!
        # Threads 5..14 are distinct conversations.
        is_shared = idx < 5
        conv_id = "CONC-SHARED" if is_shared else f"CONC-{idx}"
        idem_key = "shared-race-key" if is_shared else f"key-{idx}"
        req = ConversationIngestRequest(
            conversation_id=conv_id,
            idempotency_key=idem_key,
            agent_id="AGENT-CONC",
            customer_id=f"CUST-{idx if not is_shared else 'SHARED'}",
            transcript=[
                TranscriptTurn(turn_index=0, speaker="agent", text="Recorded line for quality."),
                TranscriptTurn(turn_index=1, speaker="customer", text="My SSN is 123-45-6789."),
            ],
        )
        with db_session_factory() as session:
            conv, dup = ingest_conversation(session, req)
            return conv.conversation_id, dup

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(15)))

    shared_results = [r for r in results if r[0] == "CONC-SHARED"]
    assert len(shared_results) == 5
    # Exactly one thread inserts; the remaining 4 detect the duplicate cleanly
    assert sum(1 for _, dup in shared_results if not dup) == 1
    assert sum(1 for _, dup in shared_results if dup) == 4

    with db_session_factory() as db:
        assert db.query(Conversation).count() == 11  # 1 shared + 10 distinct
