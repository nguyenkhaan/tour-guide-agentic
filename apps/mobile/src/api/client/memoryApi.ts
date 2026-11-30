import createClient from "openapi-fetch";

import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type MemoryItem = components["schemas"]["MemoryItemResponse"];
export type MemoryPage = components["schemas"]["MemoryPageResponse"];
export type CreateMemory = components["schemas"]["CreateMemoryRequest"];
export type UpdateMemory = components["schemas"]["UpdateMemoryRequest"];
export type MemoryQuery = NonNullable<paths["/api/memory"]["get"]["parameters"]["query"]>;
export type CreateMemoryProposal = components["schemas"]["CreateMemoryProposalRequest"];
export type MemoryProposal = components["schemas"]["MemoryProposalResponse"];
export type MemoryProposalResult = components["schemas"]["MemoryProposalResultResponse"];
export type ConfirmMemoryProposal = components["schemas"]["ConfirmMemoryProposalRequest"];
export type ApplyMemoryToTrip = components["schemas"]["ApplyMemoryProposalToTripRequest"];
export type TripOnlyMemory = components["schemas"]["TripOnlyMemoryResponse"];

export function createMemoryApi(options: HttpClientOptions = {}) {
  const transport = createConfiguredFetch(options);
  const client = createClient<paths>({ baseUrl: transport.baseUrl, fetch: transport.fetch });

  return {
    async proposeMemory(body: CreateMemoryProposal): Promise<MemoryProposalResult> {
      const result = await client.POST("/api/memory/proposals", { body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async getMemoryProposal(proposalId: string): Promise<MemoryProposal> {
      const result = await client.GET("/api/memory/proposals/{proposal_id}", { params: { path: { proposal_id: proposalId } } });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async confirmMemoryProposal(proposalId: string, body: ConfirmMemoryProposal = { consent_to_sensitive_storage: false }, signal?: AbortSignal): Promise<MemoryItem> {
      const result = await client.POST("/api/memory/proposals/{proposal_id}/confirm", { params: { path: { proposal_id: proposalId } }, body, signal });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async applyMemoryToTrip(proposalId: string, body: ApplyMemoryToTrip, signal?: AbortSignal): Promise<TripOnlyMemory> {
      const result = await client.POST("/api/memory/proposals/{proposal_id}/apply-to-trip", { params: { path: { proposal_id: proposalId } }, body, signal });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async declineMemoryProposal(proposalId: string, signal?: AbortSignal): Promise<void> {
      const result = await client.DELETE("/api/memory/proposals/{proposal_id}", { params: { path: { proposal_id: proposalId } }, signal });
      if (!result.response.ok) await throwForApiError(result.response, result.error);
    },
    async listMemory(query: MemoryQuery = {}, signal?: AbortSignal): Promise<MemoryPage> {
      const result = await client.GET("/api/memory", { params: { query }, signal });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async getMemory(memoryId: string): Promise<MemoryItem> {
      const result = await client.GET("/api/memory/{memory_id}", { params: { path: { memory_id: memoryId } } });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async createMemory(body: CreateMemory, idempotencyKey: string, signal?: AbortSignal): Promise<MemoryItem> {
      const result = await client.POST("/api/memory", { body, signal, params: { header: { "Idempotency-Key": idempotencyKey } } });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async updateMemory(memoryId: string, body: UpdateMemory, idempotencyKey: string, signal?: AbortSignal): Promise<MemoryItem> {
      const result = await client.PUT("/api/memory/{memory_id}", { body, signal, params: { path: { memory_id: memoryId }, header: { "Idempotency-Key": idempotencyKey } } });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async deleteMemory(memoryId: string, signal?: AbortSignal): Promise<void> {
      const result = await client.DELETE("/api/memory/{memory_id}", { params: { path: { memory_id: memoryId } }, signal });
      if (!result.response.ok) await throwForApiError(result.response, result.error);
    }
  };
}

export type MemoryApi = ReturnType<typeof createMemoryApi>;

export async function listAllMemory(api: Pick<MemoryApi, "listMemory">): Promise<MemoryItem[]> {
  const items: MemoryItem[] = [];
  const seen = new Set<string>();
  let cursor: string | undefined;
  do {
    const page = await api.listMemory({ limit: 100, ...(cursor ? { cursor } : {}) });
    items.push(...page.items);
    cursor = page.has_more ? page.next_cursor ?? undefined : undefined;
    if (page.has_more && (!cursor || seen.has(cursor))) throw new Error("Invalid memory pagination");
    if (cursor) seen.add(cursor);
  } while (cursor);
  return items;
}
