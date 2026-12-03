export type EvalMode = 'offline' | 'live';
export type EvalSuiteReportStatus = 'passed' | 'failed' | 'not_ready' | 'skipped';
export type EvalSuiteCatalogStatus = 'ready' | 'planned';
export type EvalJobStatus = 'queued' | 'running' | 'completed' | 'failed';
export type EvalJobCaseStatus = 'pending' | 'running' | 'pass' | 'fail' | 'error' | 'skipped';

export interface EvalSuiteSummary {
  suite_id: string;
  uc: string;
  title: string;
  status: EvalSuiteReportStatus;
  metrics: Record<string, number>;
}

export interface EvalDashboardResponse {
  finished_at: string | null;
  mode: string | null;
  cases_total: number;
  cases_passed: number;
  suites: EvalSuiteSummary[];
}

export interface EvalCaseCatalogItem {
  case_id: string;
  destination_id: string | null;
}

export interface EvalSuiteCatalogItem {
  suite_id: string;
  uc: string;
  title: string;
  status: EvalSuiteCatalogStatus;
  modes: string[];
  min_cases: number;
  cases: EvalCaseCatalogItem[];
}

export interface EvalCatalogResponse {
  suites: EvalSuiteCatalogItem[];
}

export interface StartEvalRunRequest {
  mode: EvalMode;
  suite_id?: string | null;
  case_ids?: string[] | null;
  write_report?: boolean;
}

export interface EvalJobCaseProgress {
  suite_id: string;
  uc: string;
  case_id: string;
  destination_id: string | null;
  status: EvalJobCaseStatus;
  tokens: number | null;
  cost_usd: number | null;
  latency_ms: number | null;
  run_id: string | null;
  failures: string[];
  started_at: string | null;
  finished_at: string | null;
}

export interface EvalJobStatusResponse {
  job_id: string;
  status: EvalJobStatus;
  mode: EvalMode;
  suite_id: string | null;
  requested_case_ids: string[];
  started_at: string;
  finished_at: string | null;
  total_cases: number;
  completed_cases: number;
  passed_cases: number;
  failed_cases: number;
  error_cases: number;
  total_tokens: number;
  total_cost_usd: number | null;
  mean_latency_ms: number | null;
  current_suite_id: string | null;
  current_case_id: string | null;
  report_file: string | null;
  error: string | null;
  cases: EvalJobCaseProgress[];
}

export interface EvalJobListResponse {
  items: EvalJobStatusResponse[];
}
