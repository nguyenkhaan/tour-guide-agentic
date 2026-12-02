import type { MemoryProposal, MemoryProposalResult } from "../../src/api/client/memoryApi";

export function memoryProposal(overrides: Partial<MemoryProposal> = {}): MemoryProposal {
  const now = Date.now();
  return {
    kind: "food_preference", scope: "global", sensitivity: "normal",
    value: { preference: "like", cuisine_or_dish: "vegetarian" }, source: "Tôi ăn chay",
    proposal_id: "00000000-0000-4000-8000-000000000021",
    created_at: new Date(now).toISOString(),
    confirmation_expires_at: new Date(now + 15 * 60_000).toISOString(),
    proposed_expires_at: new Date(now + 90 * 86_400_000).toISOString(),
    retention_days: 90, requires_sensitive_consent: false,
    conflicting_memory_ids: [], conflicting_memories: [], available_actions: ["save", "discard"],
    ...overrides
  };
}

export function memorySuggestion(...proposals: MemoryProposal[]): MemoryProposalResult {
  return { status: "proposed", message: "Synthetic suggestion", proposals };
}
