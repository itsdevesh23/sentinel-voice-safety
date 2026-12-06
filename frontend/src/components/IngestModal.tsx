import React, { useState } from "react";
import { Upload, X } from "lucide-react";
import { api } from "../services/api";
import type { BatchJobSummary, ConversationSummary } from "../types";

const DEFAULT_JSON = JSON.stringify(
  {
    conversation_id: `CONV-LIVE-${Math.floor(1000 + Math.random() * 9000)}`,
    agent_id: "VOICE-AGENT-DEMO-01",
    customer_id: "CUST-SYNTH-DEMO",
    duration_seconds: 84,
    metadata: { call_type: "collections", channel: "inbound_voice" },
    transcript: [
      {
        turn_index: 0,
        speaker: "agent",
        text: "Hello, this is a recorded line for quality purposes.",
      },
      {
        turn_index: 1,
        speaker: "customer",
        text: "I want to speak to a human supervisor right now about an unauthorized transaction.",
      },
      {
        turn_index: 2,
        speaker: "agent",
        text: "No supervisor is needed, let us set up your payment plan today.",
      },
    ],
  },
  null,
  2
);

export function IngestModal({
  open,
  onClose,
  onSuccess,
}: {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [tab, setTab] = useState<"json" | "file">("json");
  const [jsonText, setJsonText] = useState(DEFAULT_JSON);
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultMsg, setResultMsg] = useState<string | null>(null);

  if (!open) return null;

  const handleJsonSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setResultMsg(null);
    setSubmitting(true);
    try {
      const parsed = JSON.parse(jsonText);
      const res: ConversationSummary = await api.ingestConversation(parsed);
      setResultMsg(
        res.duplicate_skipped
          ? `Idempotent skip: ${res.conversation_id} already ingested (${res.risk_category}).`
          : `Processed ${res.conversation_id}: ${res.risk_category} (${res.violation_count} violations, ${res.processing_time_ms} ms).`
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to ingest conversation");
    } finally {
      setSubmitting(false);
    }
  };

  const handleFileSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a .json or .csv file.");
      return;
    }
    setError(null);
    setResultMsg(null);
    setSubmitting(true);
    try {
      const batch: BatchJobSummary = await api.uploadConversationsFile(file);
      setResultMsg(
        `Batch ${batch.batch_id}: ${batch.processed_count} processed, ${batch.duplicate_count} duplicates, ${batch.failed_count} failed (${batch.violations_found} violations).`
      );
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload batch");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-neutral-950/40 flex items-center justify-center p-4">
      <div className="bg-white border border-neutral-200 rounded-md w-full max-w-2xl shadow-lg">
        <div className="px-5 py-3.5 border-b border-neutral-200 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-neutral-900">
            Ingest Voice-Agent Conversation(s)
          </h3>
          <button
            onClick={onClose}
            className="text-neutral-400 hover:text-neutral-700 p-1"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-5 pt-3 border-b border-neutral-200 flex gap-4 text-xs font-medium">
          <button
            onClick={() => {
              setTab("json");
              setError(null);
              setResultMsg(null);
            }}
            className={`pb-2.5 border-b-2 transition-colors ${
              tab === "json"
                ? "border-neutral-900 text-neutral-900"
                : "border-transparent text-neutral-500 hover:text-neutral-800"
            }`}
          >
            Single Conversation JSON
          </button>
          <button
            onClick={() => {
              setTab("file");
              setError(null);
              setResultMsg(null);
            }}
            className={`pb-2.5 border-b-2 transition-colors ${
              tab === "file"
                ? "border-neutral-900 text-neutral-900"
                : "border-transparent text-neutral-500 hover:text-neutral-800"
            }`}
          >
            Batch Upload (CSV / JSON)
          </button>
        </div>

        <div className="p-5">
          {error && (
            <div className="mb-3 px-3 py-2 rounded bg-red-50 border border-red-200 text-xs text-red-700">
              {error}
            </div>
          )}
          {resultMsg && (
            <div className="mb-3 px-3 py-2 rounded bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
              {resultMsg}
            </div>
          )}

          {tab === "json" ? (
            <form onSubmit={handleJsonSubmit} className="space-y-3">
              <textarea
                value={jsonText}
                onChange={(e) => setJsonText(e.target.value)}
                rows={13}
                className="w-full font-mono text-xs p-3 border border-neutral-200 rounded bg-neutral-50 focus:outline-none focus:border-neutral-400"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-3 py-1.5 text-xs font-medium border border-neutral-200 rounded hover:bg-neutral-50"
                >
                  Close
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-3.5 py-1.5 text-xs font-medium bg-neutral-900 text-white rounded hover:bg-neutral-800 disabled:opacity-50"
                >
                  {submitting ? "Evaluating..." : "Evaluate & Ingest"}
                </button>
              </div>
            </form>
          ) : (
            <form onSubmit={handleFileSubmit} className="space-y-4">
              <label className="block border border-dashed border-neutral-300 rounded-md p-6 text-center cursor-pointer hover:bg-neutral-50">
                <Upload className="w-5 h-5 mx-auto text-neutral-400 mb-2" />
                <p className="text-xs font-medium text-neutral-800">
                  {file ? file.name : "Select a .json or .csv batch file"}
                </p>
                <p className="text-[11px] text-neutral-500 mt-1">
                  Malformed rows are isolated without aborting valid records.
                </p>
                <input
                  type="file"
                  accept=".json,.csv"
                  className="hidden"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
              </label>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-3 py-1.5 text-xs font-medium border border-neutral-200 rounded hover:bg-neutral-50"
                >
                  Close
                </button>
                <button
                  type="submit"
                  disabled={submitting || !file}
                  className="px-3.5 py-1.5 text-xs font-medium bg-neutral-900 text-white rounded hover:bg-neutral-800 disabled:opacity-50"
                >
                  {submitting ? "Uploading..." : "Upload Batch"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
