import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AgentSessionsScreen } from "../src/features/conversation/screens/AgentSessionsScreen";
import { UiLanguageContext } from "../src/config/uiLanguage";
import { relativeDate } from "../src/features/conversation/conversationCopy";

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

describe("AgentSessionsScreen", () => {
  it("renders conversation labels and relative time in English without translating the user title", async () => {
    const updated = new Date(Date.now() - 4 * 60 * 60 * 1000).toISOString();
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [{ agent_session_id: "one", title: "Hỏi về Đà Lạt", destination_id: "da-lat", trip_id: null, status: "active", updated_at: updated }] }) });
    const navigation = { navigate: jest.fn(), push: jest.fn(), getParent: jest.fn(), canGoBack: jest.fn().mockReturnValue(false) };
    render(<AuthProvider api={api}><UiLanguageContext.Provider value={{ language: "en", setLanguage: jest.fn() }}><AgentSessionsScreen navigation={navigation as never} route={{ key: "sessions", name: "AgentSessions" } as never} /></UiLanguageContext.Provider></AuthProvider>);
    expect(await screen.findByText("4 hours ago")).toBeTruthy();
    expect(screen.getByText("Place questions")).toBeTruthy();
    expect(screen.getByText("Hỏi về Đà Lạt")).toBeTruthy();
  });

  it("formats relative dates in both languages, including singular and invalid values", () => {
    const now = new Date("2026-11-22T12:00:00Z");
    expect(relativeDate("2026-11-22T11:00:00Z", now, "en")).toBe("1 hour ago");
    expect(relativeDate("2026-11-22T08:00:00Z", now, "en")).toBe("4 hours ago");
    expect(relativeDate("2026-11-21T12:00:00Z", now, "en")).toBe("Yesterday");
    expect(relativeDate("invalid", now, "en")).toBe("Unknown time");
    expect(relativeDate("2026-11-22T08:00:00Z", now)).toBe("4 giờ trước");
  });
  function renderList(api: jest.Mocked<TourGuideApi>) {
    const navigation = { navigate: jest.fn(), push: jest.fn(), getParent: jest.fn(), canGoBack: jest.fn().mockReturnValue(true), goBack: jest.fn() };
    render(<AuthProvider api={api}><AgentSessionsScreen navigation={navigation as never} route={{ key: "sessions", name: "AgentSessions" } as never} /></AuthProvider>);
    return navigation;
  }

  it("opens an ordinary place_qa session with knowledge intent and never switches kind by title", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [{ agent_session_id: "rag-1", kind: "place_qa", legacy_general_chat: false, title: "Trợ lý du lịch", destination_id: "da-lat", trip_id: null, status: "active", updated_at: "2026-11-22T00:00:00Z" }] }) });
    const navigation = renderList(api);
    fireEvent.press(await screen.findByText("Trợ lý du lịch"));
    expect(navigation.navigate).toHaveBeenCalledWith("NarrationChat", { chatIntent: "knowledge", agentSessionId: "rag-1", destinationId: "da-lat", title: "Trợ lý du lịch" });
  });

  it("opens assistant_chat sessions in AssistantChat and legacy general-chat sessions in read-only legacy mode", async () => {
    const api = createApi({
      listAgentSessions: jest.fn().mockResolvedValue({
        items: [
          { agent_session_id: "ac-1", kind: "assistant_chat", legacy_general_chat: false, title: "Hỏi kinh nghiệm", destination_id: null, trip_id: null, status: "active", updated_at: "2026-12-15T01:00:00Z" },
          { agent_session_id: "legacy-1", kind: "place_qa", legacy_general_chat: true, title: "Lên lịch cũ", destination_id: "da-lat", trip_id: null, status: "active", updated_at: "2026-12-10T01:00:00Z" }
        ]
      })
    });
    const navigation = renderList(api);

    expect(await screen.findByText("Trợ lý du lịch")).toBeTruthy();
    expect(screen.getByText("Trợ lý (phiên cũ)")).toBeTruthy();

    fireEvent.press(screen.getByText("Hỏi kinh nghiệm"));
    expect(navigation.navigate).toHaveBeenCalledWith("AssistantChat", { agentSessionId: "ac-1", title: "Hỏi kinh nghiệm" });

    fireEvent.press(screen.getByText("Lên lịch cũ"));
    expect(navigation.navigate).toHaveBeenCalledWith("NarrationChat", {
      chatIntent: "knowledge",
      legacyGeneralChat: true,
      agentSessionId: "legacy-1",
      destinationId: "da-lat",
      title: "Lên lịch cũ"
    });
  });

  it("opens the exact trip assistant session rather than the save-only composer", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [{ agent_session_id: "trip-session-1", title: "Trợ lý Đà Lạt", destination_id: "da-lat", trip_id: "trip-1", status: "active", updated_at: "2026-11-22T00:00:00Z" }] }) });
    const navigation = renderList(api);
    expect(await screen.findByText("Hỏi đáp có nguồn")).toBeTruthy();
    fireEvent.press(await screen.findByText("Trợ lý Đà Lạt"));
    expect(navigation.navigate).toHaveBeenCalledWith("TripAssistant", { tripId: "trip-1", destinationId: "da-lat", agentSessionId: "trip-session-1" });
  });

  it("sessions list opens companion by kind and labels it", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [
      { agent_session_id: "companion-1", kind: "trip_companion", title: "Trợ lý hành trình", destination_id: "da-lat", trip_id: "trip-1", status: "active", summary: null, updated_at: "2026-11-27T00:00:00Z" },
      { agent_session_id: "rag-2", kind: "place_qa", title: "Hỏi về Ga", destination_id: "da-lat", trip_id: null, status: "active", summary: null, updated_at: "2026-11-26T00:00:00Z" }
    ] }) });
    const navigation = renderList(api);

    expect(await screen.findByText("Trò chuyện xuyên suốt chuyến đi.")).toBeTruthy();
    expect(screen.getAllByText("Trợ lý hành trình").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Hỏi đáp địa điểm")).toBeTruthy();
    fireEvent.press(screen.getByText("Trò chuyện xuyên suốt chuyến đi."));
    expect(navigation.navigate).toHaveBeenCalledWith("TripCompanion", { tripId: "trip-1", destinationId: "da-lat" });
  });

  it("archived companion session asks to restore instead of opening the live conversation", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [
      { agent_session_id: "companion-old", kind: "trip_companion", title: "Trợ lý hành trình", destination_id: "da-lat", trip_id: "trip-1", status: "archived", summary: null, updated_at: "2026-11-27T00:00:00Z" }
    ] }) });
    const navigation = renderList(api);

    fireEvent.press(await screen.findByText("Trò chuyện xuyên suốt chuyến đi."));

    expect(navigation.navigate).not.toHaveBeenCalled();
    expect(await screen.findByText("Khôi phục hội thoại để mở lại.")).toBeTruthy();
  });

  it("archives on long press and undoes from the floating snackbar", async () => {
    const active = { agent_session_id: "rag-1", title: "Hỏi về Đà Lạt", destination_id: "da-lat", trip_id: null, status: "active", updated_at: "2026-11-22T00:00:00Z" };
    const updateAgentSession = jest.fn()
      .mockResolvedValueOnce({ ...active, status: "archived" })
      .mockResolvedValueOnce(active);
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [active] }), updateAgentSession } as never);
    renderList(api);
    fireEvent(await screen.findByText("Hỏi về Đà Lạt"), "longPress");
    fireEvent.press(await screen.findByTestId("sessions-action-archive"));
    expect(await screen.findByText("Đã lưu trữ hội thoại")).toBeTruthy();
    expect(updateAgentSession).toHaveBeenCalledWith("rag-1", { status: "archived" });
    expect(screen.queryByText("Hỏi về Đà Lạt")).toBeNull();
    fireEvent.press(screen.getByText("Hoàn tác"));
    await waitFor(() => expect(updateAgentSession).toHaveBeenLastCalledWith("rag-1", { status: "active" }));
    expect(await screen.findByText("Hỏi về Đà Lạt")).toBeTruthy();
    expect(screen.queryByText("Đã lưu trữ hội thoại")).toBeNull();
  });

  it("renames a conversation from the long-press sheet without archiving it", async () => {
    const active = { agent_session_id: "rag-1", title: "Hỏi đáp địa điểm", destination_id: "da-lat", trip_id: null, status: "active", summary: "Lịch sử ga", updated_at: "2026-11-22T00:00:00Z" };
    const updateAgentSession = jest.fn()
      .mockRejectedValueOnce(new ApiClientError("unavailable", "private detail", 503))
      .mockResolvedValueOnce({ ...active, title: "Đà Lạt tháng 12" });
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [active] }), updateAgentSession } as never);
    renderList(api);
    fireEvent(await screen.findByText("Lịch sử ga"), "longPress");
    fireEvent.press(await screen.findByTestId("sessions-action-rename"));
    // The kind label is not a user title, so the field starts empty and saving is disabled.
    expect(screen.getByTestId("sessions-rename-input").props.value).toBe("");
    fireEvent.press(screen.getByTestId("sessions-rename-save"));
    expect(updateAgentSession).not.toHaveBeenCalled();

    fireEvent.changeText(screen.getByTestId("sessions-rename-input"), "  Đà Lạt tháng 12  ");
    fireEvent.press(screen.getByTestId("sessions-rename-save"));
    expect(await screen.findByText("Chưa đổi được tên hội thoại. Hãy thử lại.")).toBeTruthy();
    expect(screen.queryByText("private detail")).toBeNull();

    fireEvent.press(screen.getByTestId("sessions-rename-save"));
    await waitFor(() => expect(updateAgentSession).toHaveBeenLastCalledWith("rag-1", { title: "Đà Lạt tháng 12" }));
    expect(await screen.findByText("Đà Lạt tháng 12")).toBeTruthy();
    expect(updateAgentSession).not.toHaveBeenCalledWith("rag-1", { status: "archived" });
  });

  it("asks for confirmation before restoring and explains a companion 409 conflict", async () => {
    const archived = { agent_session_id: "companion-old", kind: "trip_companion", title: "Trợ lý hành trình", destination_id: "da-lat", trip_id: "trip-1", status: "archived", summary: null, updated_at: "2026-11-27T00:00:00Z" };
    const updateAgentSession = jest.fn().mockRejectedValue(new ApiClientError("conflict", "private detail", 409));
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [archived] }), updateAgentSession } as never);
    renderList(api);
    fireEvent.press(await screen.findByText("Đã lưu trữ"));
    expect(await screen.findByText("Nhấn giữ một hội thoại để khôi phục.")).toBeTruthy();

    fireEvent(await screen.findByText("Trò chuyện xuyên suốt chuyến đi."), "longPress");
    expect(await screen.findByText("Khôi phục hội thoại?")).toBeTruthy();
    fireEvent.press(screen.getByText("Hủy"));
    expect(updateAgentSession).not.toHaveBeenCalled();

    fireEvent(screen.getByText("Trò chuyện xuyên suốt chuyến đi."), "longPress");
    fireEvent.press(await screen.findByTestId("sessions-restore-confirm"));
    await waitFor(() => expect(updateAgentSession).toHaveBeenCalledWith("companion-old", { status: "active" }));
    expect(await screen.findByText(/Chuyến đi này đang có một cuộc trò chuyện với trợ lý hành trình/)).toBeTruthy();
    expect(screen.queryByText("private detail")).toBeNull();
  });

  it("shows labeled demo sessions when the session API fails with a server error", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockRejectedValue(new ApiClientError("server", "column agent_sessions.trip_id does not exist", 500)) });
    renderList(api);

    await waitFor(() => expect(screen.getByTestId("demo-banner")).toBeTruthy());
    expect(screen.queryByText(/trip_id/)).toBeNull();
  });

  it("opens a fresh AssistantChat without creating an empty session", async () => {
    const api = createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [], next_cursor: null, has_more: false }) });
    const navigation = renderList(api);
    fireEvent.press(await screen.findByLabelText("Cuộc trò chuyện mới"));
    expect(navigation.push).toHaveBeenCalledWith("AssistantChat", undefined);
    expect(api.createAgentSession).not.toHaveBeenCalled();
  });

  it("returns from history to the assistant already in the stack", async () => {
    const navigation = renderList(createApi({ listAgentSessions: jest.fn().mockResolvedValue({ items: [] }) }));
    fireEvent.press(await screen.findByLabelText("Quay lại"));
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
  });

  it("loads all conversation pages", async () => {
    const session = { title: "Hội thoại trang sau", agent_session_id: "second", status: "active", updated_at: "2026-11-22T00:00:00Z" };
    const listAgentSessions = jest.fn().mockResolvedValueOnce({ items: [], has_more: true, next_cursor: "page-2" }).mockResolvedValueOnce({ items: [session], has_more: false });
    renderList(createApi({ listAgentSessions }));
    expect(await screen.findByText(session.title)).toBeTruthy();
    expect(listAgentSessions).toHaveBeenLastCalledWith({ status: "active", limit: 100, cursor: "page-2" });
  });

  it("refreshes the list quietly on return and keeps it when the refresh fails", async () => {
    const session = { agent_session_id: "rag-1", title: "Hỏi về Đà Lạt", destination_id: "da-lat", trip_id: null, status: "active", updated_at: "2026-11-22T00:00:00Z" };
    const listAgentSessions = jest.fn().mockResolvedValue({ items: [session] });
    const listeners: Array<() => void> = [];
    const navigation = {
      navigate: jest.fn(), push: jest.fn(), getParent: jest.fn(), canGoBack: jest.fn().mockReturnValue(true), goBack: jest.fn(),
      addListener: jest.fn((_event: string, callback: () => void) => {
        listeners.push(callback);
        return jest.fn();
      })
    };
    const now = jest.spyOn(Date, "now");
    try {
      now.mockReturnValue(1_000_000);
      render(<AuthProvider api={createApi({ listAgentSessions })}><AgentSessionsScreen navigation={navigation as never} route={{ key: "sessions", name: "AgentSessions" } as never} /></AuthProvider>);
      expect(await screen.findByText(session.title)).toBeTruthy();
      act(() => listeners.forEach((listener) => listener()));
      expect(listAgentSessions).toHaveBeenCalledTimes(1);

      now.mockReturnValue(1_010_000);
      listAgentSessions.mockRejectedValueOnce(new ApiClientError("unavailable", "offline", 503));
      act(() => listeners.forEach((listener) => listener()));
      expect(screen.queryByLabelText("Đang tải hội thoại…")).toBeNull();
      await waitFor(() => expect(listAgentSessions).toHaveBeenCalledTimes(2));
      expect(screen.getByText(session.title)).toBeTruthy();
      expect(screen.queryByText("Chưa tải được hội thoại")).toBeNull();

      now.mockReturnValue(1_020_000);
      listAgentSessions.mockRejectedValueOnce(new ApiClientError("unauthorized", "Expired", 401));
      act(() => listeners.forEach((listener) => listener()));
      expect(await screen.findByText("Cần đăng nhập")).toBeTruthy();
    } finally {
      now.mockRestore();
    }
  });
});
