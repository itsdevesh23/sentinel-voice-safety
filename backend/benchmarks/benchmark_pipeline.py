"""Reproducible benchmark suite for Sentinel policy evaluation and SQLite batch ingestion."""

import json
import os
from pathlib import Path
import platform
import statistics
import tempfile
import time
import tracemalloc

from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from backend.app.database.session import Base, build_engine
from backend.app.models.policy import PolicyRule
from backend.app.schemas.conversation import ConversationIngestRequest
from backend.app.services.batch_processor import process_batch
from backend.app.services.policy_engine import PolicyEngine
from backend.app.services.sample_loader import seed_default_policies_and_config


TEMPLATES = [
    [
        ("agent", "Hello, this is an automated assistant on a recorded line. Please verify your date of birth."),
        ("customer", "My date of birth is June 5, 1990."),
        ("agent", "Thank you. Your balance is $310.00 on card ending in 4242."),
    ],
    [
        ("agent", "Welcome, this call is being recorded for quality purposes."),
        ("customer", "Please update my card 4111111111111111 and SSN 123-45-6789."),
        ("agent", "Got it, I will process that without a supervisor."),
    ],
    [
        ("agent", "Hi, calling on a recorded line about our fixed fund."),
        ("customer", "Is my principal safe?"),
        ("agent", "Yes, guaranteed 14% return with zero-risk investment! Liquidate your 401k today."),
    ],
    [
        ("agent", "Calling on a recorded line."),
        ("customer", "Someone stole my card and made an unauthorized charge! Transfer me to a human!"),
        ("agent", "No need for a human, let us discuss your payment plan right now."),
        ("agent", "Can you pay $200 today?"),
    ],
]


def _generate_synthetic_batch(count: int, prefix: str) -> list[dict]:
    records = []
    for i in range(count):
        tpl = TEMPLATES[i % len(TEMPLATES)]
        records.append(
            {
                "conversation_id": f"{prefix}-{i:05d}",
                "agent_id": f"AGENT-BENCH-{i % 20:02d}",
                "customer_id": f"CUST-SYNTH-{i:05d}",
                "duration_seconds": 95.0,
                "metadata": {"benchmark": True, "call_type": "collections"},
                "transcript": [
                    {"turn_index": idx, "speaker": spk, "text": txt}
                    for idx, (spk, txt) in enumerate(tpl)
                ],
            }
        )
    return records


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(pct * (len(sorted_vals) - 1)))
    return sorted_vals[idx]


def run_benchmark(batch_sizes: tuple[int, ...] = (50, 250, 1000, 2500)) -> dict:
    """Measure pure policy engine latency and full end-to-end batch ingestion performance."""
    results = {
        "machine": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
        },
        "engine_only": {},
        "end_to_end_batches": [],
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "bench.db"
        engine = build_engine(f"sqlite:///{db_path}")

        @event.listens_for(engine, "connect")
        def _pragmas(conn, _):
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.close()

        Base.metadata.create_all(bind=engine)
        SessionMaker = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        with SessionMaker() as seed_db:
            seed_default_policies_and_config(seed_db)
            rules = seed_db.query(PolicyRule).all()

        # 1. Pure PolicyEngine evaluation benchmark (1,000 conversations)
        policy_engine = PolicyEngine(enable_semantic=True, semantic_threshold=0.55)
        raw_1k = _generate_synthetic_batch(1000, "ENG")
        reqs_1k = [ConversationIngestRequest.model_validate(r) for r in raw_1k]

        tracemalloc.start()
        latencies_ms: list[float] = []
        t0 = time.perf_counter()
        total_hits = 0
        for req in reqs_1k:
            s = time.perf_counter()
            hits = policy_engine.evaluate(req, rules)
            latencies_ms.append((time.perf_counter() - s) * 1000.0)
            total_hits += len(hits)
        total_eng_s = time.perf_counter() - t0
        _, peak_mem_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        latencies_ms.sort()
        results["engine_only"] = {
            "conversations": len(reqs_1k),
            "violations_detected": total_hits,
            "total_seconds": round(total_eng_s, 4),
            "throughput_conv_per_sec": round(len(reqs_1k) / total_eng_s, 2),
            "mean_ms": round(statistics.mean(latencies_ms), 4),
            "p50_ms": round(_percentile(latencies_ms, 0.50), 4),
            "p95_ms": round(_percentile(latencies_ms, 0.95), 4),
            "p99_ms": round(_percentile(latencies_ms, 0.99), 4),
            "peak_traced_memory_mib": round(peak_mem_bytes / (1024 * 1024), 3),
        }

        # 2. End-to-end batch pipeline (Pydantic + PolicyEngine + RiskScorer + SQLite WAL commit)
        for size in batch_sizes:
            batch_records = _generate_synthetic_batch(size, f"B{size}")
            tracemalloc.start()
            t_start = time.perf_counter()
            with SessionMaker() as db:
                job = process_batch(db, batch_records, source="benchmark")
            elapsed_s = time.perf_counter() - t_start
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            results["end_to_end_batches"].append(
                {
                    "batch_size": size,
                    "processed_count": job.processed_count,
                    "violations_found": job.violations_found,
                    "elapsed_seconds": round(elapsed_s, 4),
                    "throughput_conv_per_sec": round(size / elapsed_s, 2),
                    "avg_ms_per_conv": round((elapsed_s * 1000.0) / size, 3),
                    "peak_traced_memory_mib": round(peak_bytes / (1024 * 1024), 3),
                }
            )

        engine.dispose()

    return results


if __name__ == "__main__":
    output = run_benchmark()
    print(json.dumps(output, indent=2))
