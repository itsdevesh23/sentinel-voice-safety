import type {
  AuditLogEntry,
  BatchJobSummary,
  ConversationDetail,
  ConversationSummary,
  HealthResponse,
  OverviewMetrics,
  PaginatedResponse,
  PolicyRule,
  ReviewStatus,
  RiskConfig,
  SystemSettings,
  ViolationItem,
} from "../types";

const API_BASE = "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
    ...init,
  });

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const msg =
      data?.error?.message ||
      data?.detail ||
      `Request failed with status ${res.status}`;
    throw new Error(msg);
  }
  return data as T;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  });
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

const notifyUpdated = () => {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("sentinel:data-updated"));
  }
};

export const api = {
  getHealth: () => request<HealthResponse>("/health"),

  getOverview: (params?: { start_date?: string; end_date?: string; severity?: string }) =>
    request<OverviewMetrics>(`/analytics/overview${buildQuery(params || {})}`),

  getBatches: (limit = 20) =>
    request<BatchJobSummary[]>(`/analytics/batches?limit=${limit}`),

  getAuditLogs: (entityType?: string, limit = 50) =>
    request<AuditLogEntry[]>(`/analytics/audit-logs${buildQuery({ entity_type: entityType, limit })}`),

  listConversations: (params?: {
    risk_category?: string;
    severity?: string;
    agent_id?: string;
    flagged_only?: boolean;
    search?: string;
    start_date?: string;
    end_date?: string;
    page?: number;
    page_size?: number;
  }) => request<PaginatedResponse<ConversationSummary>>(`/conversations${buildQuery(params || {})}`),

  getConversation: (id: string) =>
    request<ConversationDetail>(`/conversations/${encodeURIComponent(id)}`),

  ingestConversation: async (payload: unknown) => {
    const res = await request<ConversationSummary>("/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    notifyUpdated();
    return res;
  },

  uploadConversationsFile: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    const res = await request<BatchJobSummary>("/conversations/upload", {
      method: "POST",
      body: form,
    });
    notifyUpdated();
    return res;
  },

  seedSampleData: async () => {
    const res = await request<Record<string, unknown>>("/conversations/seed-sample", {
      method: "POST",
    });
    notifyUpdated();
    return res;
  },

  listViolations: (params?: {
    severity?: string;
    category?: string;
    review_status?: string;
    policy_id?: string;
    page?: number;
    page_size?: number;
  }) => request<PaginatedResponse<ViolationItem>>(`/violations${buildQuery(params || {})}`),

  reviewViolation: async (
    violationId: string,
    payload: { review_status?: ReviewStatus; reviewer_notes?: string; reviewer_id: string }
  ) => {
    const res = await request<ViolationItem>(`/violations/${encodeURIComponent(violationId)}/review`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    notifyUpdated();
    return res;
  },

  listPolicies: () => request<PolicyRule[]>("/policies"),

  updatePolicy: async (ruleId: string, payload: { enabled?: boolean; severity?: string; actor?: string }) => {
    const res = await request<PolicyRule>(`/policies/${encodeURIComponent(ruleId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    notifyUpdated();
    return res;
  },

  getRiskConfig: () => request<RiskConfig>("/policies/risk-config"),

  updateRiskConfig: (payload: RiskConfig) =>
    request<RiskConfig>("/policies/risk-config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getSettings: () => request<SystemSettings>("/settings"),

  updateSettings: (payload: {
    enable_semantic_detector?: boolean;
    semantic_threshold?: number;
    actor?: string;
  }) =>
    request<SystemSettings>("/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
