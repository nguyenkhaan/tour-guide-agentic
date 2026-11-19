import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AgentSessionDetailScreen } from "../src/features/conversation/screens/AgentSessionDetailScreen";
import { AgentSessionsScreen } from "../src/features/conversation/screens/AgentSessionsScreen";

function createApi(overrides: Partial<jest.Mocked<TourGuideApi>> = {}): jest.Mocked<TourGuideApi> {
  return {
    getLiveness: jest.fn(),
    getSession: jest.fn(),
    register: jest.fn(),
    login: jest.fn(),
    refresh: jest.fn(),
    logout: jest.fn(),
    getProfile: jest.fn(),
    updateProfile: jest.fn(),
    listAgentSessions: jest.fn(),
    createAgentSession: jest.fn(),
    updateAgentSession: jest.fn(),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [], has_more: false, next_cursor: null }),
    createSessionMessage: jest.fn(),
    ...overrides
  } as jest.Mocked<TourGuideApi>;
}

function renderDetail(api: jest.Mocked<TourGuideApi>) {
  return render(
    <AuthProvider api={api}>
      <AgentSessionDetailScreen
        navigation={{ goBack: jest.fn(), navigate: jest.fn() } as never}
        route={{ key: "session-detail", name: "AgentSessionDetail", params: { agentSessionId: "session-1", title: "Kế hoạch Đà Lạt" } } as never}
      />
    </AuthProvider>
  );
}

describe("AgentSessionDetailScreen", () => {
  it("renders an empty conversation returned by the API", async () => {
    const api = createApi();
    renderDetail(api);

    await waitFor(() => expect(api.listSessionMessages).toHaveBeenCalledWith("session-1"));
    expect(screen.getByText("Chưa có tin nhắn")).toBeTruthy();
    expect(screen.getByLabelText("Tin nhắn")).toBeTruthy();
  });

  it("shows an authentication state for a 401 response", async () => {
    const api = createApi({
      listSessionMessages: jest.fn().mockRejectedValue(new ApiClientError("unauthorized", "Authentication required", 401))
    });
    renderDetail(api);

    await waitFor(() => expect(screen.getByText("Cần đăng nhập")).toBeTruthy());
  });

  it("falls back to a labeled demo conversation when the API cannot be reached", async () => {
    const api = createApi({
      listSessionMessages: jest.fn().mockRejectedValue(new ApiClientError("unavailable", "Offline"))
    });
    renderDetail(api);

    await waitFor(() => expect(screen.getByTestId("demo-banner")).toBeTruthy());
    expect(screen.queryByText("session-1")).toBeNull();
  });

  it("keeps a drafted message and explains a conflict from an archived session", async () => {
    const api = createApi({
      createSessionMessage: jest.fn().mockRejectedValue(new ApiClientError("conflict", "Archived agent session", 409))
    });
    renderDetail(api);

    await waitFor(() => expect(screen.getByText("Chưa có tin nhắn")).toBeTruthy());
    fireEvent.changeText(screen.getByLabelText("Tin nhắn"), "Tiếp tục kế hoạch");
    fireEvent.press(screen.getByText("Gửi"));

    await waitFor(() => expect(screen.getByText("Hội thoại đã được lưu trữ hoặc ngữ cảnh đã thay đổi nên không thể gửi tin nhắn.")).toBeTruthy());
    expect(screen.getByLabelText("Tin nhắn").props.value).toBe("Tiếp tục kế hoạch");
  });
});

describe("AgentSessionsScreen", () => {
  function renderList(api: jest.Mocked<TourGuideApi>) {
    const navigation = { navigate: jest.fn(), getParent: jest.fn() };
    render(<AuthProvider api={api}><AgentSessionsScreen navigation={navigation as never} route={{ key: "sessions", name: "AgentSessions" } as never} /></AuthProvider>);
    return navigation;
  }

  it("shows labeled demo sessions when the session API fails with a server error", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockRejectedValue(new ApiClientError("server", "column agent_sessions.trip_id does not exist", 500)) });
    renderList(api);

    await waitFor(() => expect(screen.getByTestId("demo-banner")).toBeTruthy());
    expect(screen.queryByText(/trip_id/)).toBeNull();
  });

  it("explains a failed create instead of failing silently", async () => {
    const api = createApi({
      listAgentSessions: jest.fn().mockResolvedValue({ items: [], next_cursor: null, has_more: false }),
      createAgentSession: jest.fn().mockRejectedValue(new ApiClientError("conflict", "x", 409))
    });
    renderList(api);

    await waitFor(() => expect(screen.getByText("Chưa có hội thoại")).toBeTruthy());
    fireEvent.press(screen.getByText("Cuộc trò chuyện mới"));
    await waitFor(() => expect(screen.getByText(/Không thể tạo cuộc trò chuyện/)).toBeTruthy());
  });
});
