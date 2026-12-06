import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Clock, ShieldAlert, XCircle } from "lucide-react";
import {
  Card,
  ReviewStatusBadge,
  RiskBadge,
  SampleBadge,
  SeverityBadge,
  formatCategoryLabel,
  formatDateTime,
} from "../components/Badges";
import { ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type { ConversationDetail, ReviewStatus, ViolationItem } from "../types";

function renderHighlightedText(text: string, turnViolations: ViolationItem[]): React.ReactNode {
  const activeSpans = turnViolations.filter(
    (v) =>
      v.review_status !== "false_positive" &&
      typeof v.char_start === "number" &&
      typeof v.char_end === "number" &&
      v.char_end > v.char_start &&
      v.char_end <= text.length
  );

  if (activeSpans.length === 0) {
    return text;
  }

  const sorted = [...activeSpans].sort((a, b) => (a.char_start || 0) - (b.char_start || 0));
  const segments: React.ReactNode[] = [];
  let cursor = 0;

  sorted.forEach((v, idx) => {
    const start = Math.max(cursor, v.char_start || 0);
    const end = v.char_end || start;
    if (start > cursor) {
      segments.push(<span key={`plain-${idx}`}>{text.slice(cursor, start)}</span>);
    }
    if (end > start) {
      segments.push(
        <mark
          key={`mark-${v.violation_id}-${idx}`}
          title={`${v.policy_id}: ${v.explanation}`}
          className="bg-red-100 text-red-900 px-0.5 rounded border-b border-red-400"
        >
          {text.slice(start, end)}
        </mark>
      );
      cursor = end;
    }
  });

  if (cursor < text.length) {
    segments.push(<span key="tail">{text.slice(cursor)}</span>);
  }
  return segments;
}

export function ConversationDetailPage() {
  const { conversationId } = useParams<{ conversationId: string }>();
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reviewerId, setReviewerId] = useState("compliance_reviewer_1");
  const [notesByViolation, setNotesByViolation] = useState<Record<string, string>>({});
  const [savingId, setSavingId] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!conversationId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getConversation(conversationId);
      setDetail(res);
      const initialNotes: Record<string, string> = {};
      res.violations.forEach((v) => {
        initialNotes[v.violation_id] = v.reviewer_notes || "";
      });
      setNotesByViolation(initialNotes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation");
    } finally {
      setLoading(false);
    }
  }, [conversationId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleReviewAction = async (violationId: string, status?: ReviewStatus) => {
    setSavingId(violationId);
    setError(null);
    try {
      await api.reviewViolation(violationId, {
        review_status: status,
        reviewer_notes: notesByViolation[violationId] ?? "",
        reviewer_id: reviewerId.trim() || "compliance_reviewer_1",
      });
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update violation review");
    } finally {
      setSavingId(null);
    }
  };

  if (loading && !detail) return <LoadingState label="Loading conversation audit..." />;
  if (error && !detail) return <ErrorBanner message={error} onRetry={loadDetail} />;
  if (!detail) return null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/conversations"
            className="inline-flex items-center gap-1 text-xs text-neutral-600 hover:text-neutral-950 border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold font-mono text-neutral-950">
                {detail.conversation_id}
              </h1>
              <RiskBadge category={detail.risk_category} />
              <SampleBadge metadata={detail.metadata} />
            </div>
            <p className="text-xs text-neutral-500 mt-0.5">
              Agent <span className="font-mono">{detail.agent_id}</span> &middot; Customer{" "}
              <span className="font-mono">{detail.customer_id}</span> &middot;{" "}
              {formatDateTime(detail.timestamp)} &middot; {detail.duration_seconds.toFixed(0)}s
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <label className="text-neutral-500">Reviewer ID:</label>
          <input
            type="text"
            value={reviewerId}
            onChange={(e) => setReviewerId(e.target.value)}
            className="font-mono text-xs border border-neutral-200 rounded px-2.5 py-1 bg-white w-44"
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left 2 Columns: Transcript */}
        <div className="lg:col-span-2 space-y-5">
          <Card className="p-4">
            <div className="flex items-center justify-between pb-3 border-b border-neutral-200">
              <h2 className="text-sm font-medium text-neutral-900">
                Complete Call Transcript ({detail.transcript.length} turns)
              </h2>
              <span className="text-[11px] text-neutral-400">
                Highlighted spans denote active violation evidence
              </span>
            </div>

            {detail.transcript.length === 0 ? (
              <p className="py-8 text-center text-xs text-neutral-500">
                Empty conversation transcript (0 turns recorded).
              </p>
            ) : (
              <div className="divide-y divide-neutral-100 mt-1">
                {detail.transcript.map((turn) => {
                  const turnViolations = detail.violations.filter(
                    (v) => v.turn_index === turn.turn_index
                  );
                  const hasActive = turnViolations.some(
                    (v) => v.review_status !== "false_positive"
                  );
                  return (
                    <div
                      key={turn.turn_index}
                      className={`py-3 px-2 rounded ${
                        hasActive ? "bg-red-50/40" : ""
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[11px] text-neutral-400">
                            #{turn.turn_index}
                          </span>
                          <span
                            className={`text-[11px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded ${
                              turn.speaker === "agent"
                                ? "bg-neutral-900 text-white"
                                : "bg-neutral-200 text-neutral-800"
                            }`}
                          >
                            {turn.speaker}
                          </span>
                          {turnViolations.map((v) => (
                            <span
                              key={v.violation_id}
                              className="inline-flex items-center gap-1 text-[11px] font-mono text-red-700"
                            >
                              <ShieldAlert className="w-3 h-3" />
                              {v.policy_id}
                            </span>
                          ))}
                        </div>
                        {typeof turn.start_time === "number" && (
                          <span className="text-[11px] font-mono text-neutral-400">
                            {turn.start_time.toFixed(1)}s
                          </span>
                        )}
                      </div>
                      <p className="text-xs leading-relaxed text-neutral-800 pl-7">
                        {renderHighlightedText(turn.text, turnViolations)}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          {/* Violations Investigation & Reviewer Controls */}
          <Card className="p-4 space-y-4">
            <h2 className="text-sm font-medium text-neutral-900 border-b border-neutral-200 pb-2.5">
              Triggered Policy Violations ({detail.violations.length})
            </h2>

            {detail.violations.length === 0 ? (
              <p className="text-xs text-neutral-500 py-4">
                No policy violations triggered for this conversation.
              </p>
            ) : (
              <div className="space-y-4">
                {detail.violations.map((v) => (
                  <div
                    key={v.violation_id}
                    className="border border-neutral-200 rounded-md p-3.5 space-y-2.5 bg-neutral-50/40"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-neutral-900">
                          {v.policy_id}
                        </span>
                        <span className="text-xs font-medium text-neutral-700">
                          {v.policy_name || formatCategoryLabel(v.category)}
                        </span>
                        <SeverityBadge severity={v.severity} />
                      </div>
                      <ReviewStatusBadge status={v.review_status} />
                    </div>

                    <div className="text-xs text-neutral-700">{v.explanation}</div>

                    <div className="bg-white border border-neutral-200 rounded px-3 py-2 text-xs font-mono text-neutral-800">
                      &ldquo;{v.evidence_excerpt}&rdquo;
                    </div>

                    <div className="flex flex-wrap items-center gap-3 text-[11px] text-neutral-500">
                      <span>
                        Method: <code className="text-neutral-800">{v.detection_method}</code>
                      </span>
                      {v.heuristic_score !== null && v.heuristic_score !== undefined && (
                        <span>
                          Heuristic similarity score:{" "}
                          <code className="text-neutral-800">{v.heuristic_score}</code> (not a
                          calibrated probability)
                        </span>
                      )}
                      {v.turn_index !== null && v.turn_index !== undefined && (
                        <span>Turn #{v.turn_index}</span>
                      )}
                    </div>

                    <div className="pt-2 border-t border-neutral-200 space-y-2">
                      <textarea
                        rows={2}
                        value={notesByViolation[v.violation_id] || ""}
                        onChange={(e) =>
                          setNotesByViolation((prev) => ({
                            ...prev,
                            [v.violation_id]: e.target.value,
                          }))
                        }
                        placeholder="Add compliance investigation notes..."
                        className="w-full text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white focus:outline-none focus:border-neutral-400"
                      />
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          disabled={savingId === v.violation_id}
                          onClick={() => handleReviewAction(v.violation_id, "confirmed")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-red-600 text-white rounded hover:bg-red-700 disabled:opacity-50"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Confirm Violation
                        </button>
                        <button
                          disabled={savingId === v.violation_id}
                          onClick={() => handleReviewAction(v.violation_id, "false_positive")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-white border border-neutral-300 text-neutral-700 rounded hover:bg-neutral-100 disabled:opacity-50"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          Mark False Positive
                        </button>
                        <button
                          disabled={savingId === v.violation_id}
                          onClick={() => handleReviewAction(v.violation_id, "resolved")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-emerald-600 text-white rounded hover:bg-emerald-700 disabled:opacity-50"
                        >
                          Resolve
                        </button>
                        <button
                          disabled={savingId === v.violation_id}
                          onClick={() => handleReviewAction(v.violation_id)}
                          className="ml-auto px-2.5 py-1 text-xs font-medium border border-neutral-200 bg-white rounded hover:bg-neutral-50"
                        >
                          Save Note Only
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        {/* Right Column: Risk Breakdown + Audit History */}
        <div className="space-y-5">
          <Card className="p-4 space-y-3">
            <div className="flex items-center justify-between border-b border-neutral-200 pb-2.5">
              <h2 className="text-sm font-medium text-neutral-900">Risk Score Breakdown</h2>
              <span className="text-lg font-semibold font-mono text-neutral-950">
                {detail.risk_score.toFixed(1)} / 100
              </span>
            </div>

            <p className="text-[11px] text-neutral-500 leading-relaxed">
              {detail.risk_explanation.note ||
                "Deterministic triage score based on severity weights, category multipliers, and escalation requirements."}
            </p>

            {detail.risk_explanation.weighted_contributions &&
            detail.risk_explanation.weighted_contributions.length > 0 ? (
              <div className="space-y-1.5 text-xs">
                {detail.risk_explanation.weighted_contributions.map((item, i) => (
                  <div
                    key={`${item.policy_id}-${i}`}
                    className="flex items-center justify-between py-1 border-b border-neutral-100 last:border-0"
                  >
                    <div>
                      <span className="font-mono font-medium">{item.policy_id}</span>{" "}
                      <span className="text-neutral-500">
                        ({item.base_weight} &times; {item.category_multiplier} &times;{" "}
                        {item.decay_factor})
                      </span>
                    </div>
                    <span className="font-mono font-medium">+{item.contribution}</span>
                  </div>
                ))}
                {Boolean(detail.risk_explanation.escalation_bonus) && (
                  <div className="flex items-center justify-between py-1 text-amber-700">
                    <span>Escalation requirement bonus</span>
                    <span className="font-mono">
                      +{detail.risk_explanation.escalation_bonus}
                    </span>
                  </div>
                )}
                {detail.risk_explanation.critical_floor_applied && (
                  <div className="text-[11px] text-red-700 bg-red-50 border border-red-200 rounded px-2 py-1">
                    Invariant applied: Critical policy violation enforces minimum floor score.
                  </div>
                )}
              </div>
            ) : (
              <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-2.5 py-2">
                No active violations contributing to risk score.
              </div>
            )}
          </Card>

          <Card className="p-4 space-y-3">
            <h2 className="text-sm font-medium text-neutral-900 border-b border-neutral-200 pb-2.5">
              Immutable Audit History ({detail.audit_history.length})
            </h2>
            <div className="space-y-3 max-h-96 overflow-y-auto pr-1">
              {detail.audit_history.map((a) => (
                <div key={a.audit_id} className="text-xs border-l-2 border-neutral-200 pl-3 py-0.5">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-neutral-900">{a.action}</span>
                    <span className="text-[11px] text-neutral-400 inline-flex items-center gap-1">
                      <Clock className="w-3 h-3" />
                      {formatDateTime(a.created_at)}
                    </span>
                  </div>
                  <div className="text-[11px] text-neutral-500 mt-0.5">
                    Actor: <span className="font-mono text-neutral-700">{a.actor}</span> &middot;{" "}
                    <span className="font-mono">{a.entity_id}</span>
                  </div>
                  {a.note && (
                    <div className="text-[11px] text-neutral-700 mt-1 bg-neutral-50 border border-neutral-200 rounded px-2 py-1">
                      {a.note}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
