/**
 * Shared API types. These mirror the FastAPI/Pydantic response schemas in
 * backend/app/schemas so components only render typed API data.
 */

export type Role = "student" | "parent" | "teacher" | "moderator" | "admin";
export type Language = "en" | "hi";
export type RiskLevel = "low" | "medium" | "high" | "critical";
export type Severity = "info" | "low" | "medium" | "high";
export type ScanKind = "message" | "url";
export type ScanStatus = "completed" | "failed";
export type AiStatus =
  | "not_requested"
  | "succeeded"
  | "failed"
  | "unconfigured"
  | "timeout";
export type ExplanationSource = "deterministic" | "ai";
export type EvidenceClass =
  | "verified_intelligence"
  | "direct_observation"
  | "heuristic_indicator"
  | "unverified_information"
  | "contradictory_evidence";
export type FindingCategory =
  | "impersonation"
  | "urgency"
  | "credential_request"
  | "payment_pressure"
  | "context"
  | "url_structure"
  | "lookalike_domain"
  | "homograph"
  | "shortener"
  | "reputation"
  | "other";

export interface User {
  id: number;
  email: string;
  display_name: string;
  role: Role;
  preferred_language: Language;
  created_at: string;
}

export interface AuthResponse {
  user: User;
  csrf_token: string;
  session_expires_at: string;
}

export interface LoginInput {
  email: string;
  password: string;
}

export interface RegisterInput {
  email: string;
  password: string;
  display_name: string;
}

/* ------------------------------------------------------------------ */
/* Dashboard                                                           */
/* ------------------------------------------------------------------ */

export interface ScanListItem {
  id: number;
  kind: ScanKind;
  risk_level: RiskLevel | null;
  risk_score: number | null;
  excerpt: string;
  created_at: string;
}

export interface WeeklyPoint {
  date: string;
  count: number;
}

export interface RiskDistribution {
  low: number;
  medium: number;
  high: number;
  critical: number;
}

export interface LearningSummary {
  completed: number;
  total: number;
  percent: number;
}

export interface AlertItem {
  id: number;
  title: string;
  category: string;
  severity: Severity;
  published_at: string;
}

export interface DashboardSummary {
  scans_7d: number;
  scans_30d: number;
  avg_risk_score: number | null;
  recent_scans: ScanListItem[];
  weekly_activity: WeeklyPoint[];
  risk_distribution: RiskDistribution;
  learning: LearningSummary;
  active_alerts: AlertItem[];
}

/* ------------------------------------------------------------------ */
/* Profile and privacy                                                 */
/* ------------------------------------------------------------------ */

export interface PrivacySettings {
  ai_explanations_enabled: boolean;
  community_sharing: boolean;
  retention_months: number;
  updated_at: string;
}

export interface LearningDetail {
  completed: number;
  in_progress: number;
  total: number;
  percent: number;
  quiz_accuracy: number | null;
}

export interface Profile {
  user: User;
  privacy: PrivacySettings;
  learning: LearningDetail;
}

export interface ProfileUpdate {
  display_name?: string;
  preferred_language?: Language;
}

export interface PrivacyOverview {
  settings: PrivacySettings;
  stored_scans: number;
  stored_reports: number;
  active_sessions: number;
  retention_note: string;
}

export interface PrivacyUpdate {
  ai_explanations_enabled: boolean;
  community_sharing: boolean;
  retention_months: number;
}

export interface DeleteDataResult {
  deleted_scans: number;
  deleted_reports: number;
  revoked_sessions: number;
  account_deleted: boolean;
}

/* ------------------------------------------------------------------ */
/* Activity and search                                                 */
/* ------------------------------------------------------------------ */

export interface ActivityItem {
  id: number;
  kind: ScanKind;
  status: ScanStatus;
  risk_level: RiskLevel | null;
  risk_score: number | null;
  confidence: number | null;
  ai_status: AiStatus | null;
  excerpt: string;
  created_at: string;
}

export interface ActivityPage {
  items: ActivityItem[];
  next_cursor: string | null;
}

export type SearchResultType = "all" | "lessons" | "scans" | "alerts";

export interface LessonHit {
  slug: string;
  title: string;
  module: string;
  language: Language;
  difficulty: number;
}

export interface ScanHit {
  id: number;
  kind: ScanKind;
  risk_level: RiskLevel | null;
  created_at: string;
  excerpt: string;
}

export interface AlertHit {
  id: number;
  title: string;
  summary: string;
  severity: Severity;
  published_at: string;
}

export interface SearchResponse {
  query: string;
  lessons: LessonHit[];
  scans: ScanHit[];
  alerts: AlertHit[];
  total: number;
}

/* ------------------------------------------------------------------ */
/* Scan detail                                                         */
/* ------------------------------------------------------------------ */

export interface MessageScan {
  language: Language;
  content: string;
  char_count: number;
}

export interface UrlScan {
  url_raw: string;
  url_normalized: string;
  domain: string;
  domain_punycode: string | null;
  is_punycode: boolean;
}

export interface Finding {
  id: number;
  rule_id: string;
  category: FindingCategory;
  title: string;
  description: string;
  severity: Severity;
  weight: number;
  params: Record<string, unknown> | null;
}

export interface Evidence {
  id: number;
  finding_id: number | null;
  evidence_class: EvidenceClass;
  source: string | null;
  snippet: string | null;
  notes: string | null;
}

export interface Assessment {
  risk_score: number;
  risk_level: RiskLevel;
  confidence: number;
  confidence_factors: Record<string, unknown> | null;
  score_breakdown: Record<string, number> | null;
  explanation_text: string;
  explanation_source: ExplanationSource;
  ai_status: AiStatus;
  scoring_version: string;
}

export interface ScanDetail {
  id: number;
  kind: ScanKind;
  status: ScanStatus;
  created_at: string;
  message_scan: MessageScan | null;
  url_scan: UrlScan | null;
  findings: Finding[];
  evidences: Evidence[];
  assessment: Assessment | null;
}
