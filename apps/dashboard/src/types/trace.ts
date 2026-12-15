export type TraceUseCase = 'UC-01' | 'UC-02' | 'UC-03' | 'UC-04' | 'UC-06' | 'UC-07' | 'other';
export type TraceUcFilter = 'all' | TraceUseCase;
export type AdminTraceStatus = 'success' | 'error' | 'unavailable';

export interface AdminTraceEvent {
  event_id: string;
  run_id: string;
  trip_id: string | null;
  user_id: string | null;
  destination_id: string | null;
  node: string;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
  expires_at: string;
  matched_use_cases: TraceUseCase[];
}

export interface AdminTraceRunGroup {
  run_id: string;
  trip_id: string | null;
  user_id: string | null;
  destination_id: string | null;
  use_cases: TraceUseCase[];
  started_at: string;
  ended_at: string;
  total_duration_ms: number;
  event_count: number;
  model_call_count: number;
  tool_call_count: number;
  error_count: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cached_input_tokens: number;
  total_api_cost_usd: number | null;
  status: AdminTraceStatus;
  events: AdminTraceEvent[];
}

export interface AdminTraceListResponse {
  runs: AdminTraceRunGroup[];
  uc_counts: Record<string, number>;
  total_runs: number;
  total_events: number;
}
