import type { AdminTraceListResponse, TraceUcFilter } from '../types/trace';

export interface FetchAdminTracesParams {
  uc?: TraceUcFilter;
  destinationId?: string;
  search?: string;
  limit?: number;
}

export async function fetchAdminTraces(
  params: FetchAdminTracesParams = {}
): Promise<AdminTraceListResponse> {
  const query = new URLSearchParams();
  if (params.uc && params.uc !== 'all') {
    query.set('uc', params.uc);
  }
  if (params.destinationId && params.destinationId !== 'all') {
    query.set('destination_id', params.destinationId);
  }
  if (params.search && params.search.trim()) {
    query.set('search', params.search.trim());
  }
  if (params.limit) {
    query.set('limit', String(params.limit));
  }

  const suffix = query.toString();
  const path = suffix ? `/api/admin/traces?${suffix}` : '/api/admin/traces';
  const response = await fetch(path, { cache: 'no-store' });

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

  return (await response.json()) as AdminTraceListResponse;
}
