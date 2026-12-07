import { render, screen, waitFor } from "@testing-library/react-native";
import React from "react";

import { ApiClientError } from "../src/api/client/errors";
import { createTourGuideApi, type StatusApi, type TourGuideApi } from "../src/api/client/tourGuideApi";
import { getApiBaseUrl } from "../src/config/environment";
import { StatusScreen } from "../src/features/status/screens/StatusScreen";

function buildMockApi(overrides: Partial<StatusApi> = {}): StatusApi & Partial<TourGuideApi> {
  return {
    getLiveness: jest.fn().mockResolvedValue({ status: "ok", message: "Cloudian 💙 Cloud" }),
    getSession: jest.fn().mockResolvedValue({ user_id: "local-test-user" }),
    register: jest.fn().mockResolvedValue({
      access_token: "at-1",
      refresh_token: "rt-1",
      expires_at: "2026-12-31T23:59:59Z",
      email: "traveler@example.com",
      display_name: "Test User"
    }),
    login: jest.fn().mockResolvedValue({
      access_token: "at-1",
      refresh_token: "rt-1",
      expires_at: "2026-12-31T23:59:59Z",
      email: "traveler@example.com",
      display_name: "Test User"
    }),
    refresh: jest.fn().mockResolvedValue({
      access_token: "at-2",
      expires_at: "2026-12-31T23:59:59Z"
    }),
    logout: jest.fn().mockResolvedValue(undefined),
    getProfile: jest.fn().mockResolvedValue({
      display_name: "Test User",
      preferences_json: {},
      default_budget_vnd: 5000000,
      locale: "vi",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z"
    }),
    updateProfile: jest.fn().mockResolvedValue({
      display_name: "Updated User",
      preferences_json: {},
      default_budget_vnd: 6000000,
      locale: "vi",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z"
    }),
    listAgentSessions: jest.fn().mockResolvedValue({
      items: [],
      next_cursor: null,
      total: 0
    }),
    createAgentSession: jest.fn().mockResolvedValue({
      agent_session_id: "session-1",
      destination_id: "da-lat",
      title: "Test Trip",
      status: "active",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z"
    }),
    getAgentSession: jest.fn().mockResolvedValue({
      agent_session_id: "session-1",
      destination_id: "da-lat",
      title: "Test Trip",
      status: "active",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z"
    }),
    updateAgentSession: jest.fn().mockResolvedValue({
      agent_session_id: "session-1",
      destination_id: "da-lat",
      title: "Updated Trip",
      status: "archived",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z"
    }),
    deleteAgentSession: jest.fn().mockResolvedValue(undefined),
    listSessionMessages: jest.fn().mockResolvedValue({
      items: [],
      next_cursor: null,
      total: 0
    }),
    createSessionMessage: jest.fn().mockResolvedValue({
      message_id: "msg-1",
      agent_session_id: "session-1",
      role: "user",
      content: "Hello",
      run_id: "run-1",
      created_at: "2026-01-01T00:00:00Z"
    }),
    ...overrides
  };
}

describe("getApiBaseUrl", () => {
  it("allows private LAN IPv4 addresses over HTTP for physical device development", () => {
    expect(getApiBaseUrl("http://192.168.100.107:4000/")).toBe("http://192.168.100.107:4000");
  });

  it("rejects non-local HTTP hosts", () => {
    expect(() => getApiBaseUrl("http://example.com:4000")).toThrow(
      "EXPO_PUBLIC_API_BASE_URL must use HTTPS outside local development"
    );
  });
});

describe("StatusScreen", () => {
  it("shows loading before either health request has settled", () => {
    const never = new Promise<never>(() => undefined);

    render(<StatusScreen api={buildMockApi({ getLiveness: () => never, getSession: () => never })} />);

    expect(screen.getByText("Đang kiểm tra kết nối…")).toBeTruthy();
  });

  it("shows ready after liveness and authenticated session succeed", async () => {
    render(<StatusScreen api={buildMockApi()} />);

    await waitFor(() => expect(screen.getByText("Dịch vụ đã sẵn sàng")).toBeTruthy());
    expect(screen.getByText("Đã xác thực: local-test-user")).toBeTruthy();
  });

  it("shows unauthorized when the real auth boundary rejects the token", async () => {
    render(
      <StatusScreen
        api={buildMockApi({
          getLiveness: async () => ({ status: "ok", message: "Cloudian 💙 Cloud" }),
          getSession: async () => {
            throw new ApiClientError("unauthorized", "Authentication required", 401);
          }
        })}
      />
    );

    await waitFor(() => expect(screen.getByText("Cần đăng nhập")).toBeTruthy());
  });

  it("shows unavailable when the server cannot be reached", async () => {
    render(
      <StatusScreen
        api={buildMockApi({
          getLiveness: async () => {
            throw new ApiClientError("unavailable", "Không thể kết nối máy chủ");
          }
        })}
      />
    );

    await waitFor(() => expect(screen.getByText("Dịch vụ tạm thời không khả dụng")).toBeTruthy());
  });

  it("shows the API detail for server errors", async () => {
    render(
      <StatusScreen
        api={buildMockApi({
          getLiveness: async () => {
            throw new ApiClientError("server", "Bảo trì theo kế hoạch", 500);
          }
        })}
      />
    );

    await waitFor(() => expect(screen.getByText("Bảo trì theo kế hoạch")).toBeTruthy());
  });
});

describe("createTourGuideApi Client Wrapper", () => {
  const originalFetch = global.fetch;

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("dispatches typed calls and maps error envelope details", async () => {
    const mockResponses: Record<string, { status: number; body?: unknown }> = {
      "/api/auth/register": {
        status: 200,
        body: {
          access_token: "at-1",
          refresh_token: "rt-1",
          expires_at: "2026-12-31T23:59:59Z",
          email: "user@example.com",
          display_name: "User"
        }
      },
      "/api/auth/login": {
        status: 200,
        body: {
          access_token: "at-2",
          refresh_token: "rt-2",
          expires_at: "2026-12-31T23:59:59Z",
          email: "user@example.com",
          display_name: "User"
        }
      },
      "/api/auth/refresh": {
        status: 200,
        body: {
          access_token: "at-3",
          expires_at: "2026-12-31T23:59:59Z"
        }
      },
      "/api/auth/logout": {
        status: 204
      },
      "/api/profile": {
        status: 200,
        body: {
          display_name: "User",
          preferences_json: { pace: "relaxed" },
          default_budget_vnd: 5000000,
          locale: "vi",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z"
        }
      },
      "/api/agent-sessions": {
        status: 200,
        body: {
          items: [
            {
              agent_session_id: "s-1",
              destination_id: "da-lat",
              title: "Da Lat Trip",
              status: "active",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z"
            }
          ],
          next_cursor: null,
          total: 1
        }
      },
      "/api/agent-sessions/s-1": {
        status: 200,
        body: {
          agent_session_id: "s-1",
          destination_id: "da-lat",
          title: "Da Lat Trip",
          status: "active",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z"
        }
      },
      "/api/agent-sessions/s-1/messages": {
        status: 201,
        body: {
          message_id: "m-1",
          agent_session_id: "s-1",
          role: "user",
          content: "Hello",
          run_id: "r-1",
          created_at: "2026-01-01T00:00:00Z"
        }
      }
    };

    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : "url" in input ? input.url : String(input);
      const parsed = new URL(url);
      const pathname = parsed.pathname;

      // Match exact pathnames first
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

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "auth-token-123" });

    const registered = await api.register({
      email: "user@example.com",
      password: "StrongPassword123!",
      display_name: "User"
    });
    expect(registered.access_token).toBe("at-1");

    const loggedIn = await api.login({
      email: "user@example.com",
      password: "StrongPassword123!",
      
    });
    expect(loggedIn.access_token).toBe("at-2");

    const refreshed = await api.refresh("rt-2");
    expect(refreshed.access_token).toBe("at-3");

    await expect(api.logout("rt-2")).resolves.toBeUndefined();

    const profile = await api.getProfile();
    expect(profile.display_name).toBe("User");

    const updatedProfile = await api.updateProfile({ default_budget_vnd: 5000000 });
    expect(updatedProfile.display_name).toBe("User");

    const sessions = await api.listAgentSessions({ limit: 10 });
    expect(sessions.items?.length).toBe(1);

    const session = await api.getAgentSession("s-1");
    expect(session.agent_session_id).toBe("s-1");

    const message = await api.createSessionMessage("s-1", "Hello");
    expect(message.message_id).toBe("m-1");
  });

  it("maps error status to correct ApiClientError kinds", async () => {
    global.fetch = jest.fn(async () => {
      return new Response(
        JSON.stringify({
          detail: "Validation failed: invalid email format",
          path: "/api/auth/register",
          timestamp: new Date().toISOString()
        }),
        { status: 422, headers: { "Content-Type": "application/json" } }
      );
    }) as unknown as typeof fetch;

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(
      api.register({
        email: "bad-email",
        password: "short",
        display_name: "Bad"
      })
    ).rejects.toMatchObject({
      kind: "validation_error",
      status: 422,
      message: "Validation failed: invalid email format"
    });
  });
});
