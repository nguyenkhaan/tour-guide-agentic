import type {
  EvalCatalogResponse,
  EvalDashboardResponse,
  EvalJobListResponse,
  EvalJobStatusResponse,
  StartEvalRunRequest,
} from '../types/eval';

function buildUrl(path: string): string {
  return path;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(buildUrl(path), {
    cache: 'no-store',
    ...init,
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload?.detail) detail = payload.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function fetchLatestReport(): Promise<EvalDashboardResponse> {
  return requestJson<EvalDashboardResponse>('/api/admin/evals/latest');
}

export function fetchCatalog(): Promise<EvalCatalogResponse> {
  return requestJson<EvalCatalogResponse>('/api/admin/evals/catalog');
}

export function fetchRuns(): Promise<EvalJobListResponse> {
  return requestJson<EvalJobListResponse>('/api/admin/evals/runs');
}

export function fetchRun(jobId: string): Promise<EvalJobStatusResponse> {
  return requestJson<EvalJobStatusResponse>(
    `/api/admin/evals/runs/${encodeURIComponent(jobId)}`
  );
}

export function startEvalRun(payload: StartEvalRunRequest): Promise<EvalJobStatusResponse> {
  return requestJson<EvalJobStatusResponse>('/api/admin/evals/runs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function cancelEvalRun(jobId: string): Promise<EvalJobStatusResponse> {
  return requestJson<EvalJobStatusResponse>(
    `/api/admin/evals/runs/${encodeURIComponent(jobId)}/cancel`,
    { method: 'POST' }
  );
}

export function cancelAllEvalRuns(): Promise<EvalJobListResponse> {
  return requestJson<EvalJobListResponse>('/api/admin/evals/runs/cancel-all', { method: 'POST' });
}
