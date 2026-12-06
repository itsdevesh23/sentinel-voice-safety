export type SeverityLevel = "Critical" | "High" | "Medium" | "Low";
export type RiskCategory = "Safe" | "Needs Review" | "High Risk" | "Critical";
export type ReviewStatus = "pending_review" | "confirmed" | "false_positive" | "resolved";
export type PolicyCategory =
  | "privacy"
  | "financial_safety"
  | "agent_behavior"
  | "safety_escalation";

export interface TranscriptTurn {
  turn_index: number;
  speaker: string;
  text: string;
  start_time?: number | null;
  end_time?: number | null;
}

export interface SpeakerInfo {
  role: string;
  speaker_id: string;
  label?: string | null;
}

export interface ViolationItem {
  violation_id: string;
  conversation_id: string;
  policy_id: string;
  policy_name?: string | null;
  category: string;
  severity: SeverityLevel;
  evidence_excerpt: string;
  turn_index?: number | null;
  speaker?: string | null;
  char_start?: number | null;
  char_end?: number | null;
  explanation: string;
  detection_method: string;
  heuristic_score?: number | null;
  review_status: ReviewStatus;
  reviewer_notes?: string | null;
  detected_at: string;
  reviewed_at?: string | null;
  reviewed_by?: string | null;
  agent_id?: string | null;
  customer_id?: string | null;
  conversation_risk_category?: string | null;
  audit_history?: AuditLogEntry[];
}

export interface AuditLogEntry {
  audit_id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor: string;
  previous_state_json?: Record<string, unknown> | null;
  new_state_json?: Record<string, unknown> | null;
  note?: string | null;
  created_at: string;
}

export interface ConversationSummary {
  conversation_id: string;
  idempotency_key: string;
  agent_id: string;
  customer_id: string;
  timestamp: string;
  duration_seconds: number;
  turn_count: number;
  violation_count: number;
  risk_score: number;
  risk_category: RiskCategory;
  policy_version: string;
  processing_time_ms: number;
  metadata: Record<string, unknown>;
  created_at: string;
  duplicate_skipped: boolean;
}

export interface ConversationDetail extends ConversationSummary {
  transcript: TranscriptTurn[];
  speakers: SpeakerInfo[];
  risk_explanation: {
    formula?: string;
    active_violation_count?: number;
    weighted_contributions?: Array<{
      policy_id: string;
      severity: string;
      category: string;
      base_weight: number;
      category_multiplier: number;
      weighted_value: number;
      rank: number;
      decay_factor: number;
      contribution: number;
      requires_escalation: boolean;
    }>;
    escalation_bonus?: number;
    critical_floor_applied?: boolean;
    raw_total?: number;
    final_score?: number;
    note?: string;
  };
  violations: ViolationItem[];
  audit_history: AuditLogEntry[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface PolicyRule {
  rule_id: string;
  name: string;
  category: PolicyCategory;
  severity: SeverityLevel;
  description: string;
  detection_logic: string;
  config_json: Record<string, unknown>;
  enabled: boolean;
  requires_escalation: boolean;
  version: string;
  updated_at: string;
}

export interface RiskConfig {
  severity_weights: Record<SeverityLevel, number>;
  category_multipliers: Record<string, number>;
  diminishing_factor: number;
  escalation_bonus: number;
  critical_floor_score: number;
  thresholds: {
    needs_review: number;
    high_risk: number;
    critical: number;
  };
}

export interface OverviewMetrics {
  total_conversations: number;
  conversations_with_violations: number;
  violation_rate_pct: number;
  critical_and_high_risk_cases: number;
  total_violations: number;
  pending_review_violations: number;
  confirmed_violations: number;
  false_positive_violations: number;
  avg_processing_latency_ms: number;
  p95_processing_latency_ms: number;
  violations_by_category: Array<{ category: string; count: number }>;
  violations_by_severity: Array<{ severity: string; count: number }>;
  risk_distribution: Array<{ risk_category: string; count: number }>;
}

export interface BatchJobSummary {
  batch_id: string;
  source: string;
  total_records: number;
  processed_count: number;
  duplicate_count: number;
  failed_count: number;
  violations_found: number;
  processing_time_ms: number;
  errors: Array<{ index: number; conversation_id?: string | null; error: string }>;
  created_at: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  policy_version: string;
  database_connected: boolean;
  total_conversations: number;
  total_violations: number;
  enabled_policies: number;
  total_policies: number;
  timestamp: string;
}

export interface SystemSettings {
  enable_semantic_detector: boolean;
  semantic_threshold: number;
  policy_version: string;
  environment: string;
  database_backend: string;
  risk_config: RiskConfig;
}
