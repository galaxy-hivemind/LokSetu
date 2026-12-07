// Mirrors the backend's response models (backend/app/schemas.py, backend/app/agents/schemas.py).

export type Role = "officer" | "supervisor" | "admin" | "agent";

export interface User {
  id: number;
  username: string;
  display_name: string;
  role: Role;
  department_id: string | null;
  scope: "department" | "all";
  can_view_identity: boolean;
  active: boolean;
}
export interface Citizen {
  id: number;
  email: string;
  name: string;
  picture: string | null;
}
export interface MyComplaint {
  ref_no: string;
  access_code: string;
  description: string;
  category: string | null;
  status: string;
  taluka: string;
  created_at: string;
  sla_due_at: string;
}
export type Lang = "en" | "hi" | "mr";
export type Urgency = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface Category {
  category_id: string;
  category: string;
  subcategory: string;
  responsible_department: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  default_priority: Urgency;
  auto_resolution_allowed: boolean;
}

export interface Draft {
  language: Lang;
  category_id: string | null;
  description: string | null;
  taluka: string | null;
  locality: string;
  urgency: Urgency;
  missing_details: string[];
  summary: string | null;
  sentiment: string | null;
}

export interface Suggestion {
  category_id: string;
  category: string;
  subcategory: string;
  confidence: number;
  runner_up_category_id: string | null;
  runner_up_confidence: number;
  rationale: string;
  method: string;
}

export interface Evidence {
  grievance_id: string;
  similarity: number;
  category_id: string;
  subcategory: string;
  taluka: string;
  complaint_text: string;
  resolution_text: string;
  resolution_days: number | null;
  citizen_feedback: string;
}

export interface IntakeOut {
  reply: string;
  draft: Draft;
  ready_for_confirmation: boolean;
  suggestion: Suggestion | null;
  evidence: Evidence[];
  llm: string;
  trace_id: string | null;
  note: string;
}

export interface VoiceOut {
  transcript: string;
  detected_language: string | null;
  intake: IntakeOut;
}

export interface PriorityFactors {
  severity: number;
  urgency: number;
  affected_population: number;
  vulnerability: number;
  detail?: {
    scope_words: number;
    distinct_citizens_in_incident: number;
    vulnerable_groups: string[];
    master_priority_floor: string;
  };
}

export interface Grievance {
  id: number;
  ref_no: string;
  /** "phone" when it was filed on the helpline, "web" from the portal. */
  channel?: string | null;
  language: Lang;
  original_text: string;
  transcript: string | null;
  description: string;
  taluka: string;
  locality: string;
  urgency: Urgency;
  citizen_name: string | null;
  citizen_contact: string | null;
  category_id: string;
  department_id: string;
  assignee: string | null;
  sensitive: boolean;
  identity_hiding: boolean;
  auto_resolution_allowed: boolean;
  priority: Urgency;
  priority_score: number | null;
  priority_factors: PriorityFactors | null;
  classification_confidence: number | null;
  classification_rationale: string | null;
  classification_model: string | null;
  evidence: Evidence[] | null;
  policy_decision: "AUTO_ROUTE" | "HUMAN_REVIEW" | null;
  policy_rule: string | null;
  ai_summary: string | null;
  sentiment: string | null;
  breach_risk: number | null;
  status: string;
  escalated: boolean;
  citizen_confirmed: boolean;
  sla_due_at: string;
  incident_id: number | null;
  trace_id: string | null;
  trace_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface SubmitOut {
  grievance: Grievance;
  access_code: string;
  policy: { decision: string; rule_id: string; reason: string };
  suggestion: Suggestion;
  evidence: Evidence[];
  notification: string;
  llm: string;
  trace_id: string | null;
}

export interface WorkflowEvent {
  at: string;
  label: string;
  by: "AI assistant" | "Officer" | "You" | "System";
}

export interface Timeline {
  ref_no: string;
  status: string;
  department: string;
  sla_due_at: string;
  awaiting_citizen: boolean;
  human_review: boolean;
  events: WorkflowEvent[];
}

export interface AuditEntry {
  id: number;
  actor: string;
  actor_id: string | null;
  action: string;
  model: string | null;
  confidence: number | null;
  reasoning: string | null;
  policy_rule: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  trace_id: string | null;
  timestamp: string;
}

export interface Photo {
  id: number;
  grievance_id: number;
  kind: "BEFORE" | "AFTER";
  uploaded_by: string;
  width: number;
  height: number;
  size: number;
  caption: string | null;
  created_at: string;
}

export interface PhotoVerdict {
  before_shows_issue: boolean;
  same_place_likely: "yes" | "no" | "cannot_tell";
  after_status: "resolved" | "partially_resolved" | "not_resolved" | "cannot_tell";
  confidence: number;
  observations: string;
  limits: string[];
}

export interface PhotoAssessment {
  id: number;
  before_photo_ids: number[];
  after_photo_ids: number[];
  model: string;
  result: PhotoVerdict;
  requested_by: string;
  created_at: string;
  note: string;
}

export interface CaseFile {
  grievance: Grievance;
  incident_members: { ref_no: string; status: string; taluka: string; locality: string; created_at: string }[];
  audit: AuditEntry[];
  notifications: { id: number; channel: string; message: string; created_at: string }[];
  webhooks: { id: number; direction: string; mock_webhook_id: string; event: string; delivery_status: string; created_at: string }[];
  photos: Photo[];
  photo_assessments: PhotoAssessment[];
}

export interface Alert {
  id: number;
  grievance_id: number | null;
  incident_id: number | null;
  kind: string;
  level: string;
  message: string;
  raised_by: string;
  acknowledged: boolean;
  created_at: string;
}

export interface Summary {
  total: number;
  open: number;
  by_status: Record<string, number>;
  auto_routed: number;
  human_review: number;
  sensitive_open: number;
  escalated_open: number;
  at_risk: number;
  open_alerts_by_kind: Record<string, number>;
  duplicate_groups: number;
}

export interface Bottleneck {
  department_id: string;
  department: string;
  open_cases: number;
  at_risk: number;
  breached: number;
  escalated: number;
  avg_breach_risk: number | null;
  historical_cases: number;
  historical_median_days: number | null;
  historical_sla_breach_rate: number | null;
}

export interface GeoRow {
  taluka: string;
  open_cases: number;
  at_risk: number;
  sensitive_open: number;
  escalated_open: number;
  incident_groups: number;
  avg_breach_risk: number | null;
  top_priority_score: number | null;
  top_categories: { category: string; count: number }[];
  open_alerts: number;
  repeated_issue: boolean;
}

/** Accounts offered as one-click demo sign-ins (only when the server allows it). */
export interface DemoAccount {
  username: string;
  display_name: string;
  role: string;
  department_id: string | null;
  department_name: string | null;
}
export interface DemoAccounts {
  officers: DemoAccount[];
  supervisors: DemoAccount[];
  citizen_name: string;
}
