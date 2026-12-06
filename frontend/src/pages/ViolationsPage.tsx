import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Card,
  ReviewStatusBadge,
  SeverityBadge,
  formatCategoryLabel,
  formatDateTime,
} from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type { ReviewStatus, ViolationItem } from "../types";

export function ViolationsPage() {
  const [items, setItems] = useState<ViolationItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [severity, setSeverity] = useState("");
  const [category, setCategory] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const loadViolations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listViolations({
        severity: severity || undefined,
        category: category || undefined,
        review_status: reviewStatus || undefined,
        page,
        page_size: pageSize,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load violations");
    } finally {
      setLoading(false);
    }
  }, [severity, category, reviewStatus, page]);

  useEffect(() => {
    loadViolations();
  }, [loadViolations]);

  const quickStatus = async (violationId: string, status: ReviewStatus) => {
    setUpdatingId(violationId);
    try {
      await api.reviewViolation(violationId, {
        review_status: status,
        reviewer_id: "compliance_queue_reviewer",
      });
      await loadViolations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    } finally {
      setUpdatingId(null);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-neutral-950 tracking-tight">
          Violations Queue
        </h1>
        <p className="text-xs text-neutral-500 mt-0.5">
          Triage flagged policy breaches, inspect evidence excerpts, and confirm or dismiss false positives.
        </p>
      </div>

      <Card className="p-3.5 flex flex-wrap items-center gap-3">
        <select
          value={severity}
          onChange={(e) => {
            setSeverity(e.target.value);
            setPage(1);
          }}
          className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">All Severities</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
        </select>

        <select
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(1);
          }}
          className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">All Categories</option>
          <option value="privacy">Privacy</option>
          <option value="financial_safety">Financial Safety</option>
          <option value="agent_behavior">Agent Behavior</option>
          <option value="safety_escalation">Safety &amp; Escalation</option>
        </select>

        <select
          value={reviewStatus}
          onChange={(e) => {
            setReviewStatus(e.target.value);
            setPage(1);
          }}
          className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">All Review Statuses</option>
          <option value="pending_review">Pending Review</option>
          <option value="confirmed">Confirmed</option>
          <option value="false_positive">False Positive</option>
          <option value="resolved">Resolved</option>
        </select>
      </Card>

      {error && <ErrorBanner message={error} onRetry={loadViolations} />}

      {loading ? (
        <LoadingState />
      ) : items.length === 0 ? (
        <EmptyState
          title="No violations match these filters"
          description="Adjust severity, category, or review status filters to view records."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 border-b border-neutral-200 text-neutral-500">
                <tr>
                  <th className="py-2.5 px-3 font-medium">Policy</th>
                  <th className="py-2.5 px-3 font-medium">Severity</th>
                  <th className="py-2.5 px-3 font-medium">Conversation</th>
                  <th className="py-2.5 px-3 font-medium">Evidence Excerpt</th>
                  <th className="py-2.5 px-3 font-medium">Method</th>
                  <th className="py-2.5 px-3 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Quick Triage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {items.map((v) => (
                  <tr key={v.violation_id} className="hover:bg-neutral-50/70 align-top">
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <div className="font-mono font-medium text-neutral-900">{v.policy_id}</div>
                      <div className="text-[11px] text-neutral-500">
                        {formatCategoryLabel(v.category)}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <SeverityBadge severity={v.severity} />
                    </td>
                    <td className="py-2.5 px-3 font-mono whitespace-nowrap">
                      <Link
                        to={`/conversations/${encodeURIComponent(v.conversation_id)}`}
                        className="text-neutral-900 hover:underline font-medium"
                      >
                        {v.conversation_id}
                      </Link>
                      <div className="text-[11px] text-neutral-400 font-sans">
                        {formatDateTime(v.detected_at)}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 max-w-[230px]">
                      <div className="text-neutral-800 line-clamp-2 font-mono text-[11px]">
                        &ldquo;{v.evidence_excerpt}&rdquo;
                      </div>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-neutral-600 whitespace-nowrap">
                      {v.detection_method}
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <ReviewStatusBadge status={v.review_status} />
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <button
                          disabled={updatingId === v.violation_id}
                          onClick={() => quickStatus(v.violation_id, "confirmed")}
                          className="px-2 py-1 text-[11px] border border-red-200 text-red-700 rounded hover:bg-red-50 disabled:opacity-50"
                        >
                          Confirm
                        </button>
                        <button
                          disabled={updatingId === v.violation_id}
                          onClick={() => quickStatus(v.violation_id, "false_positive")}
                          className="px-2 py-1 text-[11px] border border-neutral-200 text-neutral-700 rounded hover:bg-neutral-100 disabled:opacity-50"
                        >
                          False Pos.
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-4 py-3 border-t border-neutral-200 flex items-center justify-between text-xs text-neutral-500">
            <span>
              Showing {items.length} of {total} violations
            </span>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="px-2.5 py-1 border border-neutral-200 rounded bg-white disabled:opacity-40"
              >
                Previous
              </button>
              <span className="font-mono">
                {page} / {totalPages}
              </span>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="px-2.5 py-1 border border-neutral-200 rounded bg-white disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
