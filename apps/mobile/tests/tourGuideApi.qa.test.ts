import { ApiClientError } from "../src/api/client/errors";
import { createTourGuideApi } from "../src/api/client/tourGuideApi";

describe("Independent QA: tourGuideApi Client & Error Handling Suite", () => {
  const originalFetch = global.fetch;

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("verifies all remaining methods: updateAgentSession, deleteAgentSession, listSessionMessages", async () => {
    const mockResponses: Record<string, { status: number; body?: unknown }> = {
      "/api/agent-sessions/session-xyz": {
        status: 200,
        body: {
          agent_session_id: "session-xyz",
          destination_id: "da-lat",
          title: "Updated Title",
          status: "archived",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z"
        }
      },
      "/api/agent-sessions/session-xyz/messages": {
        status: 200,
        body: {
          items: [
            {
              message_id: "msg-100",
              agent_session_id: "session-xyz",
              role: "assistant",
              content: "Xin chào!",
              run_id: "run-100",
              created_at: "2026-01-01T00:00:00Z"
            }
          ],
          next_cursor: "cursor-2",
          total: 1
        }
      }
    };

    let capturedUrl = "";
    let capturedMethod = "";

    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : "url" in input ? input.url : String(input);
      capturedUrl = url;
      capturedMethod = init?.method ?? (typeof input === "object" && "method" in input ? (input as Request).method : "GET");

      const parsed = new URL(url);
      const pathname = parsed.pathname;

      if (capturedMethod === "DELETE" && pathname === "/api/agent-sessions/session-xyz") {
        return new Response(null, { status: 204 });
      }

      if (mockResponses[pathname]) {
        const res = mockResponses[pathname];
        return new Response(res.body ? JSON.stringify(res.body) : null, {
          status: res.status,
          headers: { "Content-Type": "application/json" }
        });
      }

      return new Response(JSON.stringify({ detail: "Not found", path: url, timestamp: new Date().toISOString() }), {
        status: 404,
        headers: { "Content-Type": "application/json" }
      });
    }) as unknown as typeof fetch;

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    // Test updateAgentSession
    const updated = await api.updateAgentSession("session-xyz", {
      title: "Updated Title",
      status: "archived"
    });
    expect(updated.title).toBe("Updated Title");
    expect(updated.status).toBe("archived");

    // Test deleteAgentSession
    await expect(api.deleteAgentSession("session-xyz")).resolves.toBeUndefined();

    // Test listSessionMessages with query parameters
    const messages = await api.listSessionMessages("session-xyz", { limit: 10, cursor: "cur-1" });
    expect(capturedUrl).toContain("limit=10");
    expect(capturedUrl).toContain("cursor=cur-1");
    expect(messages.items?.length).toBe(1);
    expect(messages.items?.[0].content).toBe("Xin chào!");
  });

  it("handles diverse HTTP error envelopes accurately (401, 409, 422, 500, 503)", async () => {
    const errorCases: Array<{ status: number; expectedKind: string; detail: string }> = [
      { status: 401, expectedKind: "unauthorized", detail: "Authentication required" },
      { status: 409, expectedKind: "conflict", detail: "Trip version conflict" },
      { status: 422, expectedKind: "validation_error", detail: "Validation failed" },
      { status: 500, expectedKind: "server", detail: "Internal server error" },
      { status: 503, expectedKind: "unavailable", detail: "Model service temporarily unavailable" },
      { status: 404, expectedKind: "unexpected", detail: "Not found" }
    ];

    for (const ec of errorCases) {
      global.fetch = jest.fn(async () => {
        return new Response(
          JSON.stringify({
            detail: ec.detail,
            path: "/api/test",
            timestamp: new Date().toISOString()
          }),
          { status: ec.status, headers: { "Content-Type": "application/json" } }
        );
      }) as unknown as typeof fetch;

      const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

      try {
        await api.getProfile();
        throw new Error(`Expected getProfile to fail with status ${ec.status}`);
      } catch (err) {
        expect(err).toBeInstanceOf(ApiClientError);
        const apiErr = err as ApiClientError;
        expect(apiErr.status).toBe(ec.status);
        expect(apiErr.kind).toBe(ec.expectedKind);
        expect(apiErr.message).toBe(ec.detail);
      }
    }
  });

  it("handles empty or non-JSON error responses gracefully", async () => {
    global.fetch = jest.fn(async () => {
      return new Response("Plain text error message", {
        status: 502,
        statusText: "Bad Gateway",
        headers: { "Content-Type": "text/plain" }
      });
    }) as unknown as typeof fetch;

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(api.getProfile()).rejects.toMatchObject({
      status: 502,
      kind: "server",
      message: "Máy chủ trả về phản hồi không hợp lệ"
    });
  });
});
