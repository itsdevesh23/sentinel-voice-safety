import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Card, formatDateTime } from "../components/Badges";
import { ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type {
  AuditLogEntry,
  BatchJobSummary,
  HealthResponse,
  OverviewMetrics,
} from "../types";

export function SystemHealthPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [batches, setBatches] = useState<BatchJobSummary[]>([]);
  const [audits, setAudits] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, m, b, a] = await Promise.all([
        api.getHealth(),
        api.getOverview(),
        api.getBatches(15),
        api.getAuditLogs(undefined, 20),
      ]);
      setHealth(h);
      setMetrics(m);
      setBatches(b);
      setAudits(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load system telemetry");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  if (loading && !health) return <LoadingState label="Loading system health..." />;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-neutral-950 tracking-tight">
            System Health &amp; Benchmarks
          </h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Live SQLite WAL status, measured ingestion latencies, batch job logs, and audit stream.
          </p>
        </div>
        <button
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 bg-white border border-neutral-200 rounded hover:bg-neutral-50"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadAll} />}

      {health && metrics && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card className="p-4">
            <div className="text-xs text-neutral-500">Service Health</div>
            <div className="text-lg font-semibold text-emerald-700 mt-1 uppercase">
              {health.status}
            </div>
            <div className="text-[11px] text-neutral-500 mt-1 font-mono">
              Env: {health.environment} &middot; DB OK
            </div>
          </Card>

          <Card className="p-4">
            <div className="text-xs text-neutral-500">Mean Call Latency</div>
            <div className="text-lg font-semibold text-neutral-950 mt-1 font-mono">
              {metrics.avg_processing_latency_ms.toFixed(3)} ms
            </div>
            <div className="text-[11px] text-neutral-500 mt-1 font-mono">
              P95: {metrics.p95_processing_latency_ms.toFixed(3)} ms
            </div>
          </Card>

          <Card className="p-4">
            <div className="text-xs text-neutral-500">Active Policy Rules</div>
            <div className="text-lg font-semibold text-neutral-950 mt-1 font-mono">
              {health.enabled_policies} / {health.total_policies}
            </div>
            <div className="text-[11px] text-neutral-500 mt-1 font-mono">
              Policy version {health.policy_version}
            </div>
          </Card>

          <Card className="p-4 min-w-0">
            <div className="text-xs text-neutral-500">Reproducible Benchmark</div>
            <div className="text-[11px] font-mono text-neutral-800 mt-1.5 bg-neutral-50 border border-neutral-200 rounded px-2 py-1 overflow-x-auto whitespace-nowrap">
              python -m backend.benchmarks.benchmark_pipeline
            </div>
            <div className="text-[11px] text-neutral-500 mt-1">
              Measures throughput, p50/p95/p99 &amp; RSS
            </div>
          </Card>
        </div>
      )}

      {/* Batch Jobs Table */}
      <Card className="overflow-hidden">
        <div className="px-4 py-3 border-b border-neutral-200">
          <h2 className="text-sm font-medium text-neutral-900">
            Recent Batch Processing Jobs
          </h2>
        </div>
        {batches.length === 0 ? (
          <p className="p-6 text-xs text-neutral-500">No batch jobs recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 border-b border-neutral-200 text-neutral-500">
                <tr>
                  <th className="py-2.5 px-3 font-medium">Batch ID</th>
                  <th className="py-2.5 px-3 font-medium">Source</th>
                  <th className="py-2.5 px-3 font-medium">Total</th>
                  <th className="py-2.5 px-3 font-medium">OK</th>
                  <th className="py-2.5 px-3 font-medium">Dup.</th>
                  <th className="py-2.5 px-3 font-medium">Failed</th>
                  <th className="py-2.5 px-3 font-medium">Viol.</th>
                  <th className="py-2.5 px-3 font-medium">Duration</th>
                  <th className="py-2.5 px-3 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {batches.map((b) => (
                  <tr key={b.batch_id} className="hover:bg-neutral-50/70">
                    <td className="py-2.5 px-3 font-mono font-medium whitespace-nowrap">{b.batch_id}</td>
                    <td className="py-2.5 px-3 font-mono text-neutral-600 whitespace-nowrap">{b.source}</td>
                    <td className="py-2.5 px-3 tabular-nums">{b.total_records}</td>
                    <td className="py-2.5 px-3 tabular-nums text-emerald-700">
                      {b.processed_count}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums text-neutral-500">
                      {b.duplicate_count}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums text-red-600">{b.failed_count}</td>
                    <td className="py-2.5 px-3 tabular-nums">{b.violations_found}</td>
                    <td className="py-2.5 px-3 font-mono whitespace-nowrap">{b.processing_time_ms.toFixed(1)} ms</td>
                    <td className="py-2.5 px-3 text-neutral-500 whitespace-nowrap">{formatDateTime(b.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Recent Immutable Audit Logs */}
      <Card className="overflow-hidden">
        <div className="px-4 py-3 border-b border-neutral-200">
          <h2 className="text-sm font-medium text-neutral-900">
            Recent Immutable Audit Log Events
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-50 border-b border-neutral-200 text-neutral-500">
              <tr>
                <th className="py-2.5 px-4 font-medium">Audit ID</th>
                <th className="py-2.5 px-4 font-medium">Entity</th>
                <th className="py-2.5 px-4 font-medium">Action</th>
                <th className="py-2.5 px-4 font-medium">Actor</th>
                <th className="py-2.5 px-4 font-medium">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {audits.map((a) => (
                <tr key={a.audit_id} className="hover:bg-neutral-50/70">
                  <td className="py-2.5 px-4 font-mono text-neutral-700">{a.audit_id}</td>
                  <td className="py-2.5 px-4 font-mono">
                    {a.entity_type}:{a.entity_id}
                  </td>
                  <td className="py-2.5 px-4 font-medium">{a.action}</td>
                  <td className="py-2.5 px-4 font-mono text-neutral-600">{a.actor}</td>
                  <td className="py-2.5 px-4 text-neutral-500">{formatDateTime(a.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
