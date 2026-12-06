import React, { useCallback, useEffect, useState } from "react";
import { Save } from "lucide-react";
import { Card } from "../components/Badges";
import { ErrorBanner, LoadingState } from "../components/StateViews";
import { api } from "../services/api";
import type { RiskConfig, SystemSettings } from "../types";

export function SettingsPage() {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [enableSemantic, setEnableSemantic] = useState(true);
  const [semanticThreshold, setSemanticThreshold] = useState(0.55);
  const [riskConfig, setRiskConfig] = useState<RiskConfig | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getSettings();
      setSettings(res);
      setEnableSemantic(res.enable_semantic_detector);
      setSemanticThreshold(res.semantic_threshold);
      setRiskConfig(res.risk_config);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!riskConfig) return;
    setSaving(true);
    setError(null);
    setSavedNotice(null);
    try {
      await api.updateSettings({
        enable_semantic_detector: enableSemantic,
        semantic_threshold: semanticThreshold,
        actor: "settings_admin",
      });
      await api.updateRiskConfig(riskConfig);
      setSavedNotice("Runtime detector and risk scoring configuration saved and audited.");
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings");
    } finally {
      setSaving(false);
    }
  };

  if (loading && !settings) return <LoadingState label="Loading system settings..." />;

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-lg font-semibold text-neutral-950 tracking-tight">
          Engine Settings &amp; Risk Weights
        </h1>
        <p className="text-xs text-neutral-500 mt-0.5">
          Configure offline semantic heuristic detection and transparent risk scoring weights.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadSettings} />}
      {savedNotice && (
        <div className="px-4 py-2.5 text-xs bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-md">
          {savedNotice}
        </div>
      )}

      {settings && riskConfig && (
        <form onSubmit={handleSave} className="space-y-5">
          <Card className="p-4 space-y-4">
            <h2 className="text-sm font-medium text-neutral-900 border-b border-neutral-200 pb-2">
              Detection Layers
            </h2>

            <div className="flex items-center justify-between">
              <div>
                <div className="text-xs font-medium text-neutral-900">
                  Offline Semantic Heuristic Detector
                </div>
                <div className="text-[11px] text-neutral-500">
                  Runs zero-API token/bigram cosine similarity when deterministic rules do not fire. Produces uncalibrated heuristic scores only.
                </div>
              </div>
              <input
                type="checkbox"
                checked={enableSemantic}
                onChange={(e) => setEnableSemantic(e.target.checked)}
                className="h-4 w-4 rounded border-neutral-300"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
              <div>
                <label className="block text-xs font-medium text-neutral-700 mb-1">
                  Semantic Similarity Threshold (0.10 - 0.99)
                </label>
                <input
                  type="number"
                  step="0.05"
                  min="0.1"
                  max="0.99"
                  value={semanticThreshold}
                  onChange={(e) => setSemanticThreshold(Number(e.target.value))}
                  className="w-full text-xs font-mono border border-neutral-200 rounded px-2.5 py-1.5"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 mb-1">
                  Database Backend &amp; Policy Version
                </label>
                <div className="text-xs font-mono bg-neutral-50 border border-neutral-200 rounded px-2.5 py-1.5 text-neutral-700">
                  {settings.database_backend} &middot; v{settings.policy_version}
                </div>
              </div>
            </div>
          </Card>

          <Card className="p-4 space-y-4">
            <h2 className="text-sm font-medium text-neutral-900 border-b border-neutral-200 pb-2">
              Configurable Risk Scoring Formula
            </h2>
            <p className="text-[11px] text-neutral-500">
              Score = min(100, sum(severity_weight * category_multiplier * diminishing_factor^rank) + escalation_bonus). Critical violations enforce a minimum floor score and never classify as Safe.
            </p>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {(["Critical", "High", "Medium", "Low"] as const).map((sev) => (
                <div key={sev}>
                  <label className="block text-[11px] font-medium text-neutral-600 mb-1">
                    {sev} Weight
                  </label>
                  <input
                    type="number"
                    step="1"
                    value={riskConfig.severity_weights[sev]}
                    onChange={(e) =>
                      setRiskConfig({
                        ...riskConfig,
                        severity_weights: {
                          ...riskConfig.severity_weights,
                          [sev]: Number(e.target.value),
                        },
                      })
                    }
                    className="w-full text-xs font-mono border border-neutral-200 rounded px-2.5 py-1.5"
                  />
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
              <div>
                <label className="block text-[11px] font-medium text-neutral-600 mb-1">
                  Diminishing Factor
                </label>
                <input
                  type="number"
                  step="0.05"
                  min="0.1"
                  max="1"
                  value={riskConfig.diminishing_factor}
                  onChange={(e) =>
                    setRiskConfig({
                      ...riskConfig,
                      diminishing_factor: Number(e.target.value),
                    })
                  }
                  className="w-full text-xs font-mono border border-neutral-200 rounded px-2.5 py-1.5"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-neutral-600 mb-1">
                  Escalation Bonus
                </label>
                <input
                  type="number"
                  step="1"
                  min="0"
                  max="50"
                  value={riskConfig.escalation_bonus}
                  onChange={(e) =>
                    setRiskConfig({
                      ...riskConfig,
                      escalation_bonus: Number(e.target.value),
                    })
                  }
                  className="w-full text-xs font-mono border border-neutral-200 rounded px-2.5 py-1.5"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-neutral-600 mb-1">
                  Critical Floor Score
                </label>
                <input
                  type="number"
                  step="1"
                  min="50"
                  max="100"
                  value={riskConfig.critical_floor_score}
                  onChange={(e) =>
                    setRiskConfig({
                      ...riskConfig,
                      critical_floor_score: Number(e.target.value),
                    })
                  }
                  className="w-full text-xs font-mono border border-neutral-200 rounded px-2.5 py-1.5"
                />
              </div>
            </div>
          </Card>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium bg-neutral-900 text-white rounded-md hover:bg-neutral-800 disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save Configuration"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
