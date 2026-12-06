# Sentinel — AI Voice Agent Safety & Invariant Verification

Sentinel is a continuous compliance auditing and invariant verification platform for autonomous voice agents. It ingests call transcripts via REST API or CSV/JSON batches, evaluates conversations through a layered deterministic and contextual policy engine, computes a transparent risk score, and provides an audit-logged investigation UI.

---

## 1. Architecture & Execution Flow

### System Layers
- **Ingestion & Idempotency (`backend/app/services/ingestion.py`, `batch_processor.py`)**: Validates payloads with Pydantic v2, computes a canonical SHA-256 content hash, enforces strict idempotency via `idempotency_key` + `conversation_id`, and isolates batch failures per record using SQLite `SAVEPOINT`s.
- **Layered Safety Policy Engine (`backend/app/policies/`, `services/policy_engine.py`)**:
  1. **Deterministic Turn Evaluators**: Regex + structural validators (e.g., Luhn checksum for payment cards) with negation and masking guards (`****1234`, `cannot guarantee`, `subject to underwriting approval`, `secure keypad`).
  2. **Contextual Multi-Turn Evaluators**: Per-conversation state machine checking identity verification before account disclosure (`PRIV-003`), opening call-recording disclosures (`BEH-002`), escalation following high-risk triggers (`ESC-001`), human-transfer deflection (`ESC-002`), and post-trigger continuation (`ESC-003`).
  3. **Configurable Policy Definitions**: Database-backed `PolicyRule` records with runtime enable/disable toggles and severity levels.
  4. **Pluggable Semantic Interface (`semantic_interface.py`)**: `SemanticDetector` ABC with an offline `LocalHeuristicSemanticDetector` (zero API keys, zero internet) emitting uncalibrated `heuristic_score` similarity values (`semantic_heuristic`).
- **Transparent Risk Scoring (`services/risk_scoring.py`)**:
  $$\text{Score} = \min\left(100,\ \sum_{i=0}^{n-1} \left(w_{\text{sev}(i)} \cdot m_{\text{cat}(i)} \cdot d^i\right) + b_{\text{esc}}\right)$$
  where $w_{\text{sev}}$ are severity weights (`Critical=45, High=25, Medium=12, Low=6`), $m_{\text{cat}}$ are category multipliers, $d=0.65$ is the diminishing factor, and $b_{\text{esc}}=15$ applies when any triggered rule requires escalation. A `Critical` violation enforces a minimum floor of `75.0` and can never be classified as `Safe`. This score is a deterministic triage index, **not** a probability of harm.
- **Immutable Audit Trail (`services/audit_service.py`)**: Append-only `audit_logs` records every ingestion, reviewer status change, false-positive override, policy toggle, and configuration change.

### Detection Limitations
- **Rule-based / Contextual**: Sensitive to novel slang, heavy ASR transcription corruption, and multi-sentence indirect phrasing not covered by explicit patterns.
- **Offline Semantic Heuristic**: Token/bigram cosine similarity against curated prototypes provides only an uncalibrated similarity score (`heuristic_score`). It does not understand negation nuance or deep pragmatics like a calibrated cross-encoder/LLM classifier.

---

## 2. Scaling to 100,000 Daily Calls (Production Architecture)

The local prototype uses FastAPI + SQLite WAL (`~80–89 conv/s` end-to-end on single-node SQLite, `~1,597 conv/s` pure policy evaluation). At 100,000 calls/day (~1.16 avg calls/s, ~15–30 calls/s peak), the architecture scales horizontally via:
1. **Asynchronous Ingestion & Queueing**: API gateway pushes validated payloads onto Kafka/SQS partitioned by `conversation_id`, returning `202 Accepted`.
2. **Stateless Worker Pools**: Horizontally scaled Python workers consume queue partitions and execute the stateless ~0.6 ms CPU policy engine concurrently.
3. **Database Migration & Indexing**: Replace SQLite with PostgreSQL using composite indexes `(risk_category, timestamp)` and `(severity, review_status)`, bulk `COPY`/`INSERT` batching, and monthly range partitioning on `conversations` and `audit_logs`.
4. **Failure Recovery & Idempotency**: Redis/PostgreSQL unique constraints on `idempotency_key` guarantee at-least-once consumer safety without duplicate violation rows; dead-letter queues isolate malformed payloads.
5. **Observability**: OpenTelemetry traces, Prometheus latency histograms (`p50/p95/p99`), and dead-letter depth alerts.

---

## 3. Technology Stack

- **Backend**: Python 3.11+, FastAPI `0.115.6`, Pydantic `2.10.4`, SQLAlchemy `2.0.36`, SQLite (WAL mode), Uvicorn `0.34.0`, Pytest `8.3.4`
- **Frontend**: React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.6`, Tailwind CSS `3.4.17`, Recharts `2.15.0`, Lucide React `0.469.0`
- **Infrastructure**: Docker (multi-stage build), Docker Compose, `.env` configuration

---

## 4. Quickstart & One-Command Execution

### Option A: Docker Compose (Containerized Setup)
```bash
docker compose up --build
```
Open **http://localhost:8000** (serves both the React compliance dashboard and the FastAPI backend, pre-seeded with synthetic sample data). *(Note: Compose syntax was validated with `docker compose config --quiet`; container build was not run on the local Windows host because the Docker Desktop daemon was stopped.)*

### Option B: Local One-Command Runner
**Windows (PowerShell):**
```powershell
.\run.ps1
```
**Linux / macOS:**
```bash
chmod +x run.sh && ./run.sh
```
For frontend hot-reload development alongside the backend:
```bash
# Terminal 1
.venv/Scripts/python -m uvicorn backend.app.main:app --reload --port 8000
# Terminal 2
cd frontend && npm run dev
```

---

## 5. API Documentation

Interactive OpenAPI docs are available at `/docs` when running. Core endpoints under `/api/v1`:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | DB connectivity, active policy count, total calls |
| `POST` | `/api/v1/conversations` | Ingest & evaluate a single conversation (`X-Idempotency-Key` supported) |
| `POST` | `/api/v1/conversations/batch` | Fault-isolated JSON batch ingestion |
| `POST` | `/api/v1/conversations/upload` | Multipart `.json` or `.csv` file upload |
| `POST` | `/api/v1/conversations/seed-sample` | Load built-in synthetic sample dataset |
| `GET` | `/api/v1/conversations` | Paginated list with risk, severity, date, and search filters |
| `GET` | `/api/v1/conversations/{id}` | Full transcript, highlighted violations, risk breakdown, audit history |
| `GET` | `/api/v1/violations` | Filterable violation queue |
| `PATCH` | `/api/v1/violations/{id}/review` | Confirm, mark false positive, resolve, or annotate (auditable + recomputes risk) |
| `GET` / `PATCH` | `/api/v1/policies`, `/api/v1/policies/{id}` | List and toggle/update policy rules |
| `GET` / `PUT` | `/api/v1/policies/risk-config` | View/update configurable risk weights and thresholds |
| `GET` | `/api/v1/analytics/overview` | Aggregated metrics, category/risk distributions, latencies |
| `GET` | `/api/v1/analytics/batches` | Batch execution summaries and per-record errors |
| `GET` | `/api/v1/analytics/audit-logs` | Append-only audit event stream |
| `GET` / `PUT` | `/api/v1/settings` | Toggle offline semantic heuristic detector & threshold |

---

## 6. Testing & Benchmarks

Run the full automated test suite (25 tests covering policies, all 10 engineering invariants, API endpoints, concurrency, and risk/audit workflows):
```bash
.venv/Scripts/python -m pytest backend/tests -v
```

Run the reproducible benchmark script:
```bash
.venv/Scripts/python -m backend.benchmarks.benchmark_pipeline
```
