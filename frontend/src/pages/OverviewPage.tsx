import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Database, Plus, RefreshCw } from "lucide-react";
import {
  Card,
  RiskBadge,
  SampleBadge,
  formatCategoryLabel,
  formatDateTime,
} from "../components/Badges";
import { IngestModal } from "../components/IngestModal";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type { ConversationSummary, OverviewMetrics } from "../types";

const RISK_COLORS: Record<string, string> = {
  Safe: "#10b981",
  "Needs Review": "#64748b",
  "High Risk": "#f59e0b",
  Critical: "#ef4444",
};

export function OverviewPage() {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [flagged, setFlagged] = useState<ConversationSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [severity, setSeverity] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [ingestOpen, setIngestOpen] = useState(false);
  const [seeding, setSeeding] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const startIso = startDate ? new Date(`${startDate}T00:00:00Z`).toISOString() : undefined;
      const endIso = endDate ? new Date(`${endDate}T23:59:59Z`).toISOString() : undefined;

      const [overviewRes, convRes] = await Promise.all([
        api.getOverview({ start_date: startIso, end_date: endIso, severity: severity || undefined }),
        api.listConversations({
          flagged_only: true,
          severity: severity || undefined,
          start_date: startIso,
          end_date: endIso,
          page: 1,
          page_size: 8,
        }),
      ]);
      setMetrics(overviewRes);
      setFlagged(convRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard metrics");
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate, severity]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSeedSample = async () => {
    setSeeding(true);
    try {
      await api.seedSampleData();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample dataset");
    } finally {
      setSeeding(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-neutral-950 tracking-tight">
            Compliance Overview
          </h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Live safety evaluation metrics computed from stored voice-agent conversations.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleSeedSample}
            disabled={seeding}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white border border-neutral-200 rounded-md hover:bg-neutral-50 text-neutral-700 disabled:opacity-50"
          >
            <Database className="w-3.5 h-3.5" />
            {seeding ? "Loading Samples..." : "Load Sample Data"}
          </button>
          <button
            onClick={() => setIngestOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-neutral-900 text-white rounded-md hover:bg-neutral-800"
          >
            <Plus className="w-3.5 h-3.5" />
            Ingest Conversation
          </button>
        </div>
      </div>

      {/* Filters */}
      <Card className="p-3.5 flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-[11px] font-medium text-neutral-500 mb-1">
            Severity Filter
          </label>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white focus:outline-none focus:border-neutral-400"
          >
            <option value="">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-medium text-neutral-500 mb-1">
            Start Date
          </label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white focus:outline-none focus:border-neutral-400"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-neutral-500 mb-1">
            End Date
          </label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white focus:outline-none focus:border-neutral-400"
          />
        </div>

        {(severity || startDate || endDate) && (
          <button
            onClick={() => {
              setSeverity("");
              setStartDate("");
              setEndDate("");
            }}
            className="text-xs text-neutral-600 hover:text-neutral-900 px-2 py-1.5"
          >
            Reset filters
          </button>
        )}

        <button
          onClick={loadData}
          className="ml-auto inline-flex items-center gap-1.5 text-xs text-neutral-600 hover:text-neutral-900 px-2.5 py-1.5 border border-neutral-200 rounded hover:bg-neutral-50"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </Card>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {loading && !metrics ? (
        <LoadingState />
      ) : metrics ? (
        <>
          {/* KPI Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4">
              <div className="text-xs text-neutral-500 font-medium">
                Conversations Processed
              </div>
              <div className="text-2xl font-semibold text-neutral-950 mt-1 tabular-nums">
                {metrics.total_conversations}
              </div>
              <div className="text-[11px] text-neutral-500 mt-1">
                {metrics.total_violations} total violations logged
              </div>
            </Card>

            <Card className="p-4">
              <div className="text-xs text-neutral-500 font-medium">
                Conversations with Violations
              </div>
              <div className="text-2xl font-semibold text-neutral-950 mt-1 tabular-nums">
                {metrics.conversations_with_violations}
              </div>
              <div className="text-[11px] text-neutral-500 mt-1">
                {metrics.violation_rate_pct}% active breach rate
              </div>
            </Card>

            <Card className="p-4">
              <div className="text-xs text-neutral-500 font-medium">
                Critical &amp; High-Risk Cases
              </div>
              <div className="text-2xl font-semibold text-red-600 mt-1 tabular-nums">
                {metrics.critical_and_high_risk_cases}
              </div>
              <div className="text-[11px] text-neutral-500 mt-1">
                {metrics.pending_review_violations} violations pending review
              </div>
            </Card>

            <Card className="p-4">
              <div className="text-xs text-neutral-500 font-medium">
                Processing Latency
              </div>
              <div className="text-2xl font-semibold text-neutral-950 mt-1 tabular-nums">
                {metrics.avg_processing_latency_ms.toFixed(2)} ms
              </div>
              <div className="text-[11px] text-neutral-500 mt-1">
                P95: {metrics.p95_processing_latency_ms.toFixed(2)} ms per call
              </div>
            </Card>
          </div>

          {/* Analytical Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card className="p-4">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-medium text-neutral-900">
                  Violations by Policy Category
                </h2>
                <span className="text-[11px] text-neutral-400">Stored records</span>
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={metrics.violations_by_category.map((d) => ({
                      ...d,
                      label: formatCategoryLabel(d.category),
                    }))}
                    margin={{ top: 8, right: 12, left: -16, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" vertical={false} />
                    <XAxis
                      dataKey="label"
                      interval={0}
                      tick={{ fontSize: 10, fill: "#525252" }}
                      axisLine={{ stroke: "#e5e5e5" }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 11, fill: "#525252" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        fontSize: "12px",
                        borderRadius: "6px",
                        borderColor: "#e5e5e5",
                      }}
                    />
                    <Bar dataKey="count" fill="#171717" radius={[3, 3, 0, 0]} barSize={34} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-medium text-neutral-900">
                  Conversation Risk Distribution
                </h2>
                <span className="text-[11px] text-neutral-400">Triage tiers</span>
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={metrics.risk_distribution}
                    margin={{ top: 8, right: 12, left: -16, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" vertical={false} />
                    <XAxis
                      dataKey="risk_category"
                      tick={{ fontSize: 11, fill: "#525252" }}
                      axisLine={{ stroke: "#e5e5e5" }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 11, fill: "#525252" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        fontSize: "12px",
                        borderRadius: "6px",
                        borderColor: "#e5e5e5",
                      }}
                    />
                    <Bar dataKey="count" radius={[3, 3, 0, 0]} barSize={36}>
                      {metrics.risk_distribution.map((entry) => (
                        <Cell
                          key={entry.risk_category}
                          fill={RISK_COLORS[entry.risk_category] || "#525252"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          {/* Recent Flagged Conversations */}
          <Card className="overflow-hidden">
            <div className="px-4 py-3 border-b border-neutral-200 flex items-center justify-between">
              <h2 className="text-sm font-medium text-neutral-900">
                Recent Flagged Conversations
              </h2>
              <Link
                to="/conversations"
                className="text-xs font-medium text-neutral-600 hover:text-neutral-950"
              >
                View all conversations &rarr;
              </Link>
            </div>
            {flagged.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  title="No flagged conversations match the active filters"
                  description="Ingest a conversation or clear date/severity filters to inspect records."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-neutral-50 border-b border-neutral-200 text-neutral-500">
                    <tr>
                      <th className="py-2.5 px-4 font-medium">Conversation ID</th>
                      <th className="py-2.5 px-4 font-medium">Agent</th>
                      <th className="py-2.5 px-4 font-medium">Customer</th>
                      <th className="py-2.5 px-4 font-medium">Risk Tier</th>
                      <th className="py-2.5 px-4 font-medium">Score</th>
                      <th className="py-2.5 px-4 font-medium">Violations</th>
                      <th className="py-2.5 px-4 font-medium">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-neutral-100">
                    {flagged.map((c) => (
                      <tr key={c.conversation_id} className="hover:bg-neutral-50/70">
                        <td className="py-2.5 px-4 font-mono">
                          <Link
                            to={`/conversations/${encodeURIComponent(c.conversation_id)}`}
                            className="text-neutral-900 font-medium hover:underline mr-2"
                          >
                            {c.conversation_id}
                          </Link>
                          <SampleBadge metadata={c.metadata} />
                        </td>
                        <td className="py-2.5 px-4 text-neutral-700 font-mono">{c.agent_id}</td>
                        <td className="py-2.5 px-4 text-neutral-600 font-mono">{c.customer_id}</td>
                        <td className="py-2.5 px-4">
                          <RiskBadge category={c.risk_category} />
                        </td>
                        <td className="py-2.5 px-4 font-mono tabular-nums text-neutral-900">
                          {c.risk_score.toFixed(1)}
                        </td>
                        <td className="py-2.5 px-4 tabular-nums">{c.violation_count}</td>
                        <td className="py-2.5 px-4 text-neutral-500">{formatDateTime(c.timestamp)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      ) : null}

      <IngestModal
        open={ingestOpen}
        onClose={() => setIngestOpen(false)}
        onSuccess={loadData}
      />
    </div>
  );
}
