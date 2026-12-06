"""Fault-isolated batch processing pipeline for JSON and CSV uploads."""

import csv
from datetime import datetime, timezone
import io
import json
import time
from typing import Any
import uuid
from pydantic import ValidationError
from sqlalchemy.orm import Session

from backend.app.core.exceptions import SentinelError
from backend.app.models.batch_job import BatchJob
from backend.app.schemas.batch import BatchRecordError
from backend.app.schemas.conversation import ConversationIngestRequest
from backend.app.services.ingestion import ingest_conversation


def parse_csv_conversations(csv_text: str) -> list[dict[str, Any]]:
    """
    Parse CSV rows into raw conversation dicts.

    Supports either a `transcript_json` column (JSON array of turns) or a pipe/newline
    formatted `transcript` column (e.g. `agent: Hello | customer: Hi`).
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[dict[str, Any]] = []
    for row in reader:
        raw: dict[str, Any] = {
            "conversation_id": row.get("conversation_id", ""),
            "agent_id": row.get("agent_id", ""),
            "customer_id": row.get("customer_id", ""),
            "duration_seconds": row.get("duration_seconds") or 0,
        }
        if row.get("timestamp"):
            raw["timestamp"] = row["timestamp"]
        if row.get("idempotency_key"):
            raw["idempotency_key"] = row["idempotency_key"]

        if row.get("transcript_json"):
            try:
                raw["transcript"] = json.loads(row["transcript_json"])
            except json.JSONDecodeError:
                raw["transcript"] = "MALFORMED_JSON_TRANSCRIPT"
        elif row.get("transcript"):
            turns = []
            for idx, segment in enumerate(row["transcript"].split("|")):
                seg = segment.strip()
                if not seg:
                    continue
                if ":" in seg:
                    spk, txt = seg.split(":", 1)
                    turns.append({"turn_index": idx, "speaker": spk.strip(), "text": txt.strip()})
                else:
                    turns.append({"turn_index": idx, "speaker": "agent", "text": seg})
            raw["transcript"] = turns
        else:
            raw["transcript"] = []

        if row.get("metadata_json"):
            try:
                raw["metadata"] = json.loads(row["metadata_json"])
            except json.JSONDecodeError:
                raw["metadata"] = {"csv_metadata_parse_error": True}
        elif row.get("call_type"):
            raw["metadata"] = {"call_type": row["call_type"]}

        records.append(raw)
    return records


def process_batch(
    db: Session,
    raw_records: list[Any],
    *,
    source: str = "api",
) -> BatchJob:
    """
    Validate, evaluate, and store a batch of conversations.

    Each record is isolated in a nested transaction (SAVEPOINT) so malformed or
    conflicting records never corrupt successfully processed records.
    """
    started = time.perf_counter()
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.now(timezone.utc)

    batch_job = BatchJob(
        batch_id=batch_id,
        source=source,
        total_records=len(raw_records),
        created_at=now,
    )
    db.add(batch_job)
    db.flush()

    processed_count = 0
    duplicate_count = 0
    failed_count = 0
    violations_found = 0
    errors: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_records):
        conv_id_hint = item.get("conversation_id") if isinstance(item, dict) else None
        try:
            if not isinstance(item, dict):
                raise ValueError("Conversation record must be a JSON object.")
            req = ConversationIngestRequest.model_validate(item)
            conv, duplicate_skipped = ingest_conversation(
                db, req, batch_id=batch_id, commit=False
            )
            if duplicate_skipped:
                duplicate_count += 1
            else:
                processed_count += 1
                violations_found += len(conv.violations)
        except ValidationError as exc:
            failed_count += 1
            errors.append(
                BatchRecordError(
                    index=idx,
                    conversation_id=str(conv_id_hint) if conv_id_hint else None,
                    error=f"Validation error: {exc.errors()[0].get('msg', str(exc))}",
                ).model_dump()
            )
        except SentinelError as exc:
            failed_count += 1
            errors.append(
                BatchRecordError(
                    index=idx,
                    conversation_id=str(conv_id_hint) if conv_id_hint else None,
                    error=exc.message,
                ).model_dump()
            )
        except Exception as exc:
            failed_count += 1
            errors.append(
                BatchRecordError(
                    index=idx,
                    conversation_id=str(conv_id_hint) if conv_id_hint else None,
                    error=str(exc),
                ).model_dump()
            )

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
    batch_job.processed_count = processed_count
    batch_job.duplicate_count = duplicate_count
    batch_job.failed_count = failed_count
    batch_job.violations_found = violations_found
    batch_job.processing_time_ms = elapsed_ms
    batch_job.errors_json = errors

    db.commit()
    db.refresh(batch_job)
    return batch_job
