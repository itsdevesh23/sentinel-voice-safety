import { useCallback, useEffect, useState } from "react";
import { Card, SeverityBadge, formatCategoryLabel } from "../components/Badges";
import { ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type { PolicyRule } from "../types";

export function PoliciesPage() {
  const [policies, setPolicies] = useState<PolicyRule[]>([]);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);

  const loadPolicies = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listPolicies();
      setPolicies(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load policies");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPolicies();
  }, [loadPolicies]);

  const handleToggle = async (rule: PolicyRule) => {
    setTogglingId(rule.rule_id);
    try {
      const updated = await api.updatePolicy(rule.rule_id, {
        enabled: !rule.enabled,
        actor: "compliance_admin",
      });
      setPolicies((prev) =>
        prev.map((p) => (p.rule_id === updated.rule_id ? updated : p))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update policy");
    } finally {
      setTogglingId(null);
    }
  };

  const visible = categoryFilter
    ? policies.filter((p) => p.category === categoryFilter)
    : policies;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-neutral-950 tracking-tight">
            Safety Policies
          </h1>
          <p className="text-xs text-neutral-500 mt-0.5">
            Configurable deterministic and contextual rules. Disabled rules never emit new violations.
          </p>
        </div>

        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="text-xs border border-neutral-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">All Categories ({policies.length})</option>
          <option value="privacy">Privacy</option>
          <option value="financial_safety">Financial Safety</option>
          <option value="agent_behavior">Agent Behavior</option>
          <option value="safety_escalation">Safety &amp; Escalation</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadPolicies} />}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {visible.map((rule) => (
            <Card
              key={rule.rule_id}
              className={`p-4 flex flex-col justify-between gap-3 ${
                !rule.enabled ? "opacity-65 bg-neutral-50" : ""
              }`}
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-xs font-semibold text-neutral-900 whitespace-nowrap">
                        {rule.rule_id}
                      </span>
                      <SeverityBadge severity={rule.severity} />
                      <span className="text-[11px] px-1.5 py-0.5 rounded bg-neutral-100 text-neutral-600 whitespace-nowrap">
                        {formatCategoryLabel(rule.category)}
                      </span>
                    </div>
                    <h3 className="text-sm font-medium text-neutral-950 mt-1">
                      {rule.name}
                    </h3>
                  </div>

                  <button
                    disabled={togglingId === rule.rule_id}
                    onClick={() => handleToggle(rule)}
                    className={`px-2.5 py-1 text-xs font-medium rounded border transition-colors ${
                      rule.enabled
                        ? "bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100"
                        : "bg-white text-neutral-600 border-neutral-300 hover:bg-neutral-100"
                    }`}
                  >
                    {rule.enabled ? "Enabled" : "Disabled"}
                  </button>
                </div>

                <p className="text-xs text-neutral-600 leading-relaxed">
                  {rule.description}
                </p>

                <div className="text-[11px] bg-neutral-50 border border-neutral-200 rounded p-2.5 text-neutral-700">
                  <span className="font-semibold text-neutral-800">Detection Logic: </span>
                  {rule.detection_logic}
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px] text-neutral-500 pt-2 border-t border-neutral-100">
                <span>
                  Mandatory Escalation:{" "}
                  <strong className="text-neutral-800">
                    {rule.requires_escalation ? "Yes" : "No"}
                  </strong>
                </span>
                <span className="font-mono">v{rule.version}</span>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
