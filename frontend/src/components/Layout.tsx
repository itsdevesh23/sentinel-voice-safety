import React, { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  FileText,
  LayoutDashboard,
  MessageSquare,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { api } from "../services/api";
import type { HealthResponse } from "../types";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/conversations", label: "Conversations", icon: MessageSquare },
  { to: "/violations", label: "Violations", icon: AlertTriangle },
  { to: "/policies", label: "Policies", icon: FileText },
  { to: "/health", label: "System Health", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);

  useEffect(() => {
    let active = true;
    const fetchHealth = () => {
      api
        .getHealth()
        .then((res) => {
          if (active) {
            setHealth(res);
            setHealthError(false);
          }
        })
        .catch(() => {
          if (active) setHealthError(true);
        });
    };
    fetchHealth();
    const onUpdated = () => fetchHealth();
    window.addEventListener("sentinel:data-updated", onUpdated);
    const timer = setInterval(fetchHealth, 30000);
    return () => {
      active = false;
      window.removeEventListener("sentinel:data-updated", onUpdated);
      clearInterval(timer);
    };
  }, []);

  return (
    <div className="min-h-screen flex bg-neutral-50 text-neutral-900">
      <aside className="w-60 shrink-0 bg-white border-r border-neutral-200 flex flex-col justify-between sticky top-0 h-screen">
        <div>
          <div className="h-14 px-4 flex items-center gap-2.5 border-b border-neutral-200">
            <div className="w-7 h-7 rounded bg-neutral-900 text-white flex items-center justify-center">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-neutral-950 leading-none">
                Sentinel
              </div>
              <div className="text-[11px] text-neutral-500 mt-0.5">
                Voice Safety Audit
              </div>
            </div>
          </div>

          <nav className="p-2.5 space-y-0.5">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors ${
                    isActive
                      ? "bg-neutral-100 text-neutral-950 font-medium"
                      : "text-neutral-600 hover:bg-neutral-50 hover:text-neutral-900"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="p-3 border-t border-neutral-200 text-xs">
          <div className="flex items-center justify-between text-neutral-600">
            <span className="flex items-center gap-1.5">
              <span
                className={`w-2 h-2 rounded-full ${
                  healthError
                    ? "bg-red-500"
                    : health?.database_connected
                      ? "bg-emerald-500"
                      : "bg-neutral-300"
                }`}
              />
              {healthError ? "API Offline" : "Engine Online"}
            </span>
            <span className="font-mono text-[11px] text-neutral-400">
              v{health?.policy_version || "1.0.0"}
            </span>
          </div>
          {health && (
            <div className="mt-1.5 text-[11px] text-neutral-500 flex justify-between">
              <span>{health.enabled_policies}/{health.total_policies} rules active</span>
              <span>{health.total_conversations} calls</span>
            </div>
          )}
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 bg-white border-b border-neutral-200 px-6 flex items-center justify-between sticky top-0 z-10">
          <div className="text-xs text-neutral-500 font-medium">
            Autonomous Voice-Agent Compliance &amp; Invariant Verification
          </div>
          <div className="flex items-center gap-3 text-xs text-neutral-500">
            <span className="px-2 py-0.5 rounded bg-neutral-100 border border-neutral-200 text-neutral-700 font-mono">
              Deterministic + Contextual Engine
            </span>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
