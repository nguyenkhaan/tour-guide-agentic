import { createMemoryApi, type CreateMemory, type MemoryItem, type MemoryProposal } from "../src/api/client/memoryApi";

const body: CreateMemory = {
  kind: "pace", scope: "global", sensitivity: "normal", consent_to_sensitive_storage: false,
  value: { preferred_pace: "relaxed" }, source: "Synthetic explicit preference"
};
const item: MemoryItem = {
  kind: body.kind, scope: body.scope, sensitivity: body.sensitivity, value: body.value,
  source: body.source, memory_id: "00000000-0000-4000-8000-000000000001",
  created_at: "2026-11-19T00:00:00Z", updated_at: "2026-11-19T00:00:00Z",
  expires_at: "2027-02-17T00:00:00Z"
};

afterEach(() => jest.restoreAllMocks());

it("applies a proposal only to the current trip without sending storage consent or private content", async () => {
  const receipt = { constraint_id: "00000000-0000-4000-8000-000000000002", trip_id: "00000000-0000-4000-8000-000000000003", destination_id: "da-lat", expires_at: "2026-11-20T00:15:00Z", storage: "session_only" };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(new Response(JSON.stringify(receipt), { status: 200, headers: { "content-type": "application/json" } }));
  const api = createMemoryApi({ baseUrl: "http://127.0.0.1:4000" });
  await expect(api.applyMemoryToTrip(receipt.constraint_id, { expected_version: 2 })).resolves.toEqual(receipt);
  const request = fetchSpy.mock.calls[0][0] as Request;
  expect(request.url).toContain(`/api/memory/proposals/${receipt.constraint_id}/apply-to-trip`);
  await expect(request.json()).resolves.toEqual({ expected_version: 2 });
  expect(request.headers.get("Idempotency-Key")).toBeNull();
});

it("proposes, fetches, confirms and declines through generated contracts without manual write keys", async () => {
  const proposal: MemoryProposal = {
    kind: item.kind, scope: item.scope, sensitivity: item.sensitivity, value: item.value,
    source: item.source, proposal_id: "00000000-0000-4000-8000-000000000002",
    created_at: item.created_at, retention_days: 90, requires_sensitive_consent: false,
    conflicting_memory_ids: [], conflicting_memories: [],
    proposed_expires_at: item.expires_at, confirmation_expires_at: "2026-11-19T00:15:00Z"
  };
  const json = (value: unknown) => new Response(JSON.stringify(value), { status: 200, headers: { "content-type": "application/json" } });
  const fetchSpy = jest.spyOn(global, "fetch")
    .mockResolvedValueOnce(json({ status: "proposed", proposals: [proposal], message: "Synthetic suggestion" }))
    .mockResolvedValueOnce(json(proposal))
    .mockResolvedValueOnce(json(item))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  const api = createMemoryApi({ baseUrl: "http://127.0.0.1:4000" });
  await api.proposeMemory({ statement: "Tôi thích lịch trình nhẹ nhàng", scope: "global" });
  const proposed = fetchSpy.mock.calls[0][0] as Request;
  expect(proposed.headers.get("Idempotency-Key")).toBeNull();
  await expect(proposed.json()).resolves.toEqual({ statement: "Tôi thích lịch trình nhẹ nhàng", scope: "global" });
  await api.getMemoryProposal(proposal.proposal_id);
  await api.confirmMemoryProposal(proposal.proposal_id);
  const confirmed = fetchSpy.mock.calls[2][0] as Request;
  expect(confirmed.headers.get("Idempotency-Key")).toBeNull();
  expect(confirmed.url).toContain(`/api/memory/proposals/${proposal.proposal_id}/confirm`);
  await expect(confirmed.json()).resolves.toEqual({ consent_to_sensitive_storage: false });
  await expect(api.declineMemoryProposal(proposal.proposal_id)).resolves.toBeUndefined();
});

it("sends generated DTOs, auth, write keys and optimistic timestamps without owner fields", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () => new Response(JSON.stringify(item), { status: 200, headers: { "content-type": "application/json" } }));
  const api = createMemoryApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "synthetic-access" });
  await api.createMemory(body, "synthetic-create-key");
  let request = fetchSpy.mock.calls[0][0] as Request;
  expect(request.headers.get("Idempotency-Key")).toBe("synthetic-create-key");
  expect(request.headers.get("Authorization")).toBe("Bearer synthetic-access");
  await expect(request.json()).resolves.toEqual(body);
  await api.updateMemory(item.memory_id, { ...body, expected_updated_at: item.updated_at }, "synthetic-update-key");
  request = fetchSpy.mock.calls[1][0] as Request;
  expect(request.method).toBe("PUT");
  expect(request.headers.get("Idempotency-Key")).toBe("synthetic-update-key");
  await expect(request.json()).resolves.toEqual({ ...body, expected_updated_at: item.updated_at });
});

it("passes destination and cursor filters through the generated list client", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(new Response(JSON.stringify({ items: [item], has_more: false, next_cursor: null }), { status: 200, headers: { "content-type": "application/json" } }));
  const api = createMemoryApi({ baseUrl: "http://127.0.0.1:4000" });
  await api.listMemory({ destination_id: "da-lat", limit: 5, cursor: "synthetic-cursor" });
  const url = new URL((fetchSpy.mock.calls[0][0] as Request).url);
  expect(url.searchParams.get("destination_id")).toBe("da-lat");
  expect(url.searchParams.get("cursor")).toBe("synthetic-cursor");
  expect(url.searchParams.get("limit")).toBe("5");
});

it("accepts a 204 delete and maps conflict without retrying the write", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(new Response(null, { status: 204 })).mockResolvedValueOnce(new Response(JSON.stringify({ path: "/api/memory", timestamp: item.updated_at, detail: "Memory has changed" }), { status: 409, headers: { "content-type": "application/json" } }));
  const api = createMemoryApi({ baseUrl: "http://127.0.0.1:4000" });
  await expect(api.deleteMemory(item.memory_id)).resolves.toBeUndefined();
  await expect(api.createMemory(body, "synthetic-create-key")).rejects.toMatchObject({ kind: "conflict" });
  expect(fetchSpy).toHaveBeenCalledTimes(2);
});
