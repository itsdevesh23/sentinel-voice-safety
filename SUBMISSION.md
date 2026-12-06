# Sentinel — Yubi Engineering Campus Challenge Submission

- **Candidate Name:** Munagala Devesh
- **College & Roll Number:** Vellore Institute of Technology / `[ROLL_NUMBER]`
- **GitHub Repository:** https://github.com/itsdevesh23/sentinel-voice-safety
- **Commit SHA:** `29b220b` (implementation commit)

---

## 1. Problem Definition

Autonomous voice agents in regulated financial workflows (collections, card support, loan origination, wealth advisory) carry compliance risks: PII/PCI exposure, unauthorized financial commitments, missing disclosures, coercive language, and ignored escalations. At 100,000 daily calls, manual QA sampling cannot verify invariants continuously. Sentinel audits every call deterministically, anchors traceable evidence, scores risk, and logs reviewer decisions in an immutable audit trail.

## 2. Solution Approach with Use Case

Sentinel enforces 12 configurable rules across four domains (`privacy`, `financial_safety`, `agent_behavior`, `safety_escalation`). Use case: during an outbound collections call, if a synthetic borrower invokes attorney representation (`ESC-003`) or requests a supervisor (`ESC-002`), Sentinel's multi-turn evaluators check whether subsequent agent turns initiate handoff. If the agent instead threatens arrest (`BEH-001`) or offers an unauthorized write-off (`FIN-001`), Sentinel anchors each breach to turn indices and character spans, flags the call `Critical`, and routes it for review.

## 3. User Interface Design

Built with React, TypeScript, Tailwind CSS, and Recharts in a restrained, high-density compliance dashboard:
- **Overview**: KPI cards (processed calls, breach rate, critical/high-risk count, mean/P95 latency), date/severity filters, category/risk charts, and flagged call queue.
- **Conversations & Investigation**: Searchable call table drilling into speaker-labeled transcripts with highlighted violation spans, risk breakdown, reviewer actions (`Confirmed`, `False Positive`, `Resolved`, notes), and immutable audit timeline.
- **Violations, Policies, System Health & Settings**: Triage queue, rule toggles, batch error inspector, and risk-weight controls. Synthetic records carry a `Sample` badge.

## 4. System Architecture & Technical Approach

- **Backend**: FastAPI + Pydantic v2 + SQLAlchemy 2.0 + SQLite (WAL mode + `PRAGMA foreign_keys=ON`). Business logic (`ingestion.py`, `policy_engine.py`, `risk_scoring.py`, `batch_processor.py`, `audit_service.py`) is decoupled from API routers and ORM models.
- **Layered Detection**: (1) Deterministic turn regex + Luhn checksum validators with negation/masking guards; (2) Contextual multi-turn state machines (verification-before-disclosure, opening disclosures, post-trigger escalation windows); (3) DB-backed rule enablement/config; (4) Offline pluggable `SemanticDetector` (`LocalHeuristicSemanticDetector`) emitting uncalibrated `heuristic_score` similarity values with zero external API dependencies.
- **Risk Scoring**: Configurable weighted sum with category multipliers, diminishing multi-violation decay ($0.65^{\text{rank}}$), escalation bonus, and a `Critical` floor (`75.0`). False-positive reviews dynamically recompute conversation risk.

## 5. Invariants, Concurrency & Edge Conditions

All 10 engineering invariants are enforced and proven by 25 automated `pytest` cases:
1. **Idempotency**: `idempotency_key` + canonical SHA-256 `payload_hash` prevent duplicate processing (`200 OK` on replay, `409 Conflict` on mismatch). Under 8-thread concurrent collisions, unique constraints + IntegrityError recovery ensure exactly one write.
2. **Referential & Evidence Integrity**: Foreign keys link violations to conversations/policies; dataclass guards require non-empty `evidence_excerpt`.
3. **Critical Safety Floor**: Critical violations can never classify as `Safe`.
4. **Batch Fault Isolation**: Per-record SQLite `SAVEPOINT`s (`begin_nested()`) isolate malformed rows without corrupting valid batch records.
5. **Determinism & Isolation**: Pure per-conversation `EvaluationContext` guarantees zero cross-call state leakage; disabled rules emit zero violations; invalid inputs return structured JSON `422/400/404/409` envelopes.

## 6. Empirical Benchmarks & Performance Metrics

Measured via `python -m backend.benchmarks.benchmark_pipeline` on Windows 10 (build 26300), Python 3.11.4, Intel64 (12 CPUs), SQLite WAL:
- **Pure Policy Engine (1,000 calls, 1,500 violations)**: `1,596.53 conv/s`, mean `0.621 ms`, P95 `1.190 ms`, P99 `1.971 ms`, peak traced memory `0.082 MiB`.
- **End-to-End Batch Ingestion (validation + evaluation + risk + SQLite commit)**:
  - 50 calls: `0.613 s` (`81.61 conv/s`, `12.25 ms/conv`, `0.528 MiB`)
  - 250 calls: `3.077 s` (`81.26 conv/s`, `12.31 ms/conv`, `0.238 MiB`)
  - 1,000 calls: `12.455 s` (`80.29 conv/s`, `12.46 ms/conv`, `0.319 MiB`)
  - 2,500 calls: `28.216 s` (`88.60 conv/s`, `11.29 ms/conv`, `0.211 MiB`)

## 7. Trade-Off Analysis & Scalability Limits

Single-node SQLite limits write throughput (~80–89 conv/s) due to per-record transaction serialization, whereas CPU policy evaluation achieves ~1,597 conv/s. Regex/contextual rules ensure determinism and zero API cost but can miss heavily paraphrased breaches or ASR-garbled audio; the offline semantic heuristic lacks calibrated probabilities. Scaling to 100,000+ daily calls requires Kafka/SQS ingestion buffering, stateless worker pools, PostgreSQL with partitioned tables and bulk writes, and optional calibrated ML/LLM secondary classifiers.

## 8. AI Assistance Audit Log

- **AI Tools Used**: Antigravity coding assistant for scaffolding modules, React UI components, test cases, and documentation.
- **Verified AI-Generated Bug Caught & Fixed**: During initial `pytest` execution, two AI-generated defects failed immediately: (1) `compute_payload_hash` hashed an auto-generated `datetime.now()` default `timestamp`, causing identical idempotent retries to return `409 Conflict`; (2) `validation_error_handler` passed raw Pydantic `ValueError` objects inside `ctx` to `JSONResponse`, raising `TypeError` on `422` errors, while span deduplication collapsed multiple `PRIV-001` findings in one turn. All three were diagnosed from test tracebacks and fixed before final verification.
