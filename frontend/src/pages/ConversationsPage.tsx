import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { Card, RiskBadge, SampleBadge, formatDateTime } from "../components/Badges";
import { IngestModal } from "../components/IngestModal";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type { ConversationSummary } from "../types";

export function ConversationsPage() {
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [search, setSearch] = useState("");
  const [riskCategory, setRiskCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ingestOpen, setIngestOpen] = useState(false);

  const loadConversations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listConversations({
        search: search || undefined,
        risk_category: riskCategory || undefined,
        severity: severity || undefined,
        flagged_only: flaggedOnly || undefined,
        page,
        page_size: pageSize,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversations");
    } finally {
      setLoading(false);
    }
  }, [search, riskCategory, severity, flaggedOnly, page]);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-neutral-950 tracking-tight">
            Conversations
          </h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Audited voice-agent call records. Select any conversation ID to open the full investigation view.
          </p>
        </div>
        <button
          onClick={() => setIngestOpen(true)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-neutral-900 text-white rounded-md hover:bg-neutral-800"
        >
          <Plus className="w-3.5 h-3.5" />
          Ingest / Upload
        </button>
      </div>

      <Card className="p-3.5 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 text-neutral-400 absolute left-2.5 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search ID, agent, or customer..."
            className="w-full text-xs pl-8 pr-3 py-1.5 border border-neutral-200 rounded bg-white focus:outline-none focus:border-neutral-400"
          />
        </div>

        <select
          value={riskCategory}
          onChange={(e) => {
            setRiskCategory(e.target.value);
            setPage(1);
          }}
          className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">All Risk Tiers</option>
          <option value="Critical">Critical</option>
          <option value="High Risk">High Risk</option>
          <option value="Needs Review">Needs Review</option>
          <option value="Safe">Safe</option>
        </select>

        <select
          value={severity}
          onChange={(e) => {
            setSeverity(e.target.value);
            setPage(1);
          }}
          className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">Any Violation Severity</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
        </select>

        <label className="inline-flex items-center gap-1.5 text-xs text-neutral-700 cursor-pointer">
          <input
            type="checkbox"
            checked={flaggedOnly}
            onChange={(e) => {
              setFlaggedOnly(e.target.checked);
              setPage(1);
            }}
            className="rounded border-neutral-300"
          />
          Flagged only
        </label>
      </Card>

      {error && <ErrorBanner message={error} onRetry={loadConversations} />}

      {loading ? (
        <LoadingState />
      ) : items.length === 0 ? (
        <EmptyState
          title="No conversations found"
          description="Try adjusting your search or filter criteria, or ingest a new conversation."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 border-b border-neutral-200 text-neutral-500">
                <tr>
                  <th className="py-2.5 px-3 font-medium">Conversation ID</th>
                  <th className="py-2.5 px-3 font-medium">Agent ID</th>
                  <th className="py-2.5 px-3 font-medium">Customer ID</th>
                  <th className="py-2.5 px-3 font-medium">Turns</th>
                  <th className="py-2.5 px-3 font-medium">Viol.</th>
                  <th className="py-2.5 px-3 font-medium">Risk Tier</th>
                  <th className="py-2.5 px-3 font-medium">Score</th>
                  <th className="py-2.5 px-3 font-medium">Latency</th>
                  <th className="py-2.5 px-3 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {items.map((c) => (
                  <tr key={c.conversation_id} className="hover:bg-neutral-50/70">
                    <td className="py-2.5 px-3 font-mono whitespace-nowrap">
                      <Link
                        to={`/conversations/${encodeURIComponent(c.conversation_id)}`}
                        className="text-neutral-900 font-medium hover:underline mr-1.5"
                      >
                        {c.conversation_id}
                      </Link>
                      <SampleBadge metadata={c.metadata} />
                    </td>
                    <td className="py-2.5 px-3 font-mono text-neutral-700 whitespace-nowrap">{c.agent_id}</td>
                    <td className="py-2.5 px-3 font-mono text-neutral-600 whitespace-nowrap">{c.customer_id}</td>
                    <td className="py-2.5 px-3 tabular-nums">{c.turn_count}</td>
                    <td className="py-2.5 px-3 tabular-nums font-medium">{c.violation_count}</td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <RiskBadge category={c.risk_category} />
                    </td>
                    <td className="py-2.5 px-3 font-mono tabular-nums whitespace-nowrap">{c.risk_score.toFixed(1)}</td>
                    <td className="py-2.5 px-3 font-mono text-neutral-500 whitespace-nowrap">
                      {c.processing_time_ms.toFixed(2)} ms
                    </td>
                    <td className="py-2.5 px-3 text-neutral-500 whitespace-nowrap">{formatDateTime(c.timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-4 py-3 border-t border-neutral-200 flex items-center justify-between text-xs text-neutral-500">
            <span>
              Showing {items.length} of {total} conversations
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

      <IngestModal
        open={ingestOpen}
        onClose={() => setIngestOpen(false)}
        onSuccess={loadConversations}
      />
    </div>
  );
}
