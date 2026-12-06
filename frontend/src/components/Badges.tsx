import React from "react";
import type { RiskCategory, ReviewStatus, SeverityLevel } from "../types";

export function SeverityBadge({ severity }: { severity: SeverityLevel | string }) {
  const styles: Record<string, string> = {
    Critical: "bg-red-50 text-red-700 border-red-200",
    High: "bg-amber-50 text-amber-700 border-amber-200",
    Medium: "bg-yellow-50 text-yellow-700 border-yellow-200",
    Low: "bg-neutral-100 text-neutral-700 border-neutral-200",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded border ${
        styles[severity] || styles.Low
      }`}
    >
      {severity}
    </span>
  );
}

export function RiskBadge({ category }: { category: RiskCategory | string }) {
  const styles: Record<string, string> = {
    Critical: "bg-red-50 text-red-700 border-red-200",
    "High Risk": "bg-amber-50 text-amber-700 border-amber-200",
    "Needs Review": "bg-neutral-100 text-neutral-800 border-neutral-300",
    Safe: "bg-emerald-50 text-emerald-700 border-emerald-200",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 text-xs font-medium rounded border ${
        styles[category] || styles["Needs Review"]
      }`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          category === "Critical"
            ? "bg-red-600"
            : category === "High Risk"
              ? "bg-amber-500"
              : category === "Safe"
                ? "bg-emerald-600"
                : "bg-neutral-500"
        }`}
      />
      {category}
    </span>
  );
}

export function ReviewStatusBadge({ status }: { status: ReviewStatus | string }) {
  const labels: Record<string, string> = {
    pending_review: "Pending Review",
    confirmed: "Confirmed",
    false_positive: "False Positive",
    resolved: "Resolved",
  };
  const styles: Record<string, string> = {
    pending_review: "bg-amber-50 text-amber-700 border-amber-200",
    confirmed: "bg-red-50 text-red-700 border-red-200",
    false_positive: "bg-neutral-100 text-neutral-600 border-neutral-200",
    resolved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded border ${
        styles[status] || styles.pending_review
      }`}
    >
      {labels[status] || status}
    </span>
  );
}

export function SampleBadge({ metadata }: { metadata?: Record<string, unknown> }) {
  if (!metadata || metadata.is_sample !== true) return null;
  return (
    <span
      title="Synthetic sample conversation record"
      className="inline-flex items-center px-1.5 py-0.5 text-[11px] font-medium rounded bg-neutral-100 text-neutral-600 border border-neutral-200"
    >
      Sample
    </span>
  );
}

export function formatCategoryLabel(category: string): string {
  const map: Record<string, string> = {
    privacy: "Privacy",
    financial_safety: "Financial Safety",
    agent_behavior: "Agent Behavior",
    safety_escalation: "Safety & Escalation",
  };
  return map[category] || category;
}

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = "" }) => (
  <div className={`bg-white border border-neutral-200 rounded-md ${className}`}>
    {children}
  </div>
);
