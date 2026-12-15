import { fireEvent, render, screen } from "@testing-library/react-native";

import type { TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AgentSessionDetailScreen } from "../src/features/conversation/screens/AgentSessionDetailScreen";

jest.mock("react-native-safe-area-context", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const mock = require("react-native-safe-area-context/jest/mock").default;
  return { ...mock, useSafeAreaInsets: () => ({ top: 0, right: 0, bottom: 24, left: 0 }) };
});

function makeApi(overrides: Partial<TourGuideApi> = {}): TourGuideApi {
  return {
    getDestinations: jest.fn().mockResolvedValue({
      items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", data_version: "2026.12", timezone: "Asia/Ho_Chi_Minh" }]
    }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    getAgentSession: jest.fn(),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [], has_more: false, next_cursor: null }),
    getSessionPlanState: jest.fn().mockResolvedValue({ proposals: [], created_plans: [] }),
    listSessionPlanJobs: jest.fn().mockResolvedValue({ items: [] }),
    getTripCompanion: jest.fn().mockResolvedValue({
      session: null,
      messages: { items: [], has_more: false, next_cursor: null },
      active_run: null
    }),
    getTrip: jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      title: "Đà Lạt cuối tuần",
      status: "planned",
      version: 1
    }),
    ...overrides
  } as unknown as TourGuideApi;
}

describe("Task 13 cutover routing & legacy read-only history", () => {
  it("dispatches assistant_chat session detail to AssistantChatScreen by server kind", async () => {
    const api = makeApi({
      getAgentSession: jest.fn().mockResolvedValue({
        agent_session_id: "ac-1",
        kind: "assistant_chat",
        legacy_general_chat: false,
        title: "Hỏi kinh nghiệm",
        destination_id: null,
        trip_id: null,
        status: "active",
        created_at: "2026-12-15T00:00:00Z",
        updated_at: "2026-12-15T00:00:00Z"
      }),
      listSessionMessages: jest.fn().mockResolvedValue({
        items: [
          {
            message_id: "m-1",
            agent_session_id: "ac-1",
            role: "assistant",
            content: "Xin chào từ Trợ lý du lịch mới.",
            citations_json: [],
            metadata_json: {},
            created_at: "2026-12-15T00:00:01Z"
          }
        ],
        has_more: false,
        next_cursor: null
      })
    });
    const navigation = {
      navigate: jest.fn(),
      push: jest.fn(),
      goBack: jest.fn(),
      canGoBack: () => true,
      addListener: jest.fn(() => jest.fn())
    };
    render(
      <AuthProvider api={api}>
        <AgentSessionDetailScreen
          navigation={navigation as never}
          route={{ key: "detail-1", name: "AgentSessionDetail", params: { agentSessionId: "ac-1", title: "Hỏi kinh nghiệm" } }}
        />
      </AuthProvider>
    );

    expect(await screen.findByText("Xin chào từ Trợ lý du lịch mới.")).toBeTruthy();
    expect(screen.getByTestId("assistant-chat-list")).toBeTruthy();
  });

  it("keeps legacy general-chat history and created plans readable while blocking legacy approval and offering new AssistantChat", async () => {
    const api = makeApi({
      getAgentSession: jest.fn().mockResolvedValue({
        agent_session_id: "legacy-1",
        kind: "place_qa",
        legacy_general_chat: true,
        title: "Trò chuyện cũ",
        destination_id: "da-lat",
        trip_id: null,
        status: "active",
        created_at: "2026-12-10T00:00:00Z",
        updated_at: "2026-12-10T00:00:00Z"
      }),
      listSessionMessages: jest.fn().mockResolvedValue({
        items: [
          {
            message_id: "legacy-m-1",
            agent_session_id: "legacy-1",
            role: "assistant",
            content: "Kế hoạch nháp cũ đã tạo.",
            citations_json: [],
            metadata_json: { request_intent: "auto" },
            plan_proposal: {
              proposal_id: "00000000-0000-4000-8000-000000000099",
              status: "superseded",
              plan_count: 1,
              plans: []
            },
            created_plans: [
              {
                trip_id: "trip-old-1",
                title: "Đà Lạt 2 ngày cũ",
                destination_id: "da-lat",
                status: "draft",
                created_at: "2026-12-10T00:00:01Z"
              }
            ],
            created_at: "2026-12-10T00:00:01Z"
          }
        ],
        has_more: false,
        next_cursor: null
      })
    });
    const navigation = {
      navigate: jest.fn(),
      push: jest.fn(),
      goBack: jest.fn(),
      canGoBack: () => true,
      addListener: jest.fn(() => jest.fn())
    };
    render(
      <AuthProvider api={api}>
        <AgentSessionDetailScreen
          navigation={navigation as never}
          route={{ key: "detail-legacy", name: "AgentSessionDetail", params: { agentSessionId: "legacy-1", title: "Trò chuyện cũ" } }}
        />
      </AuthProvider>
    );

    expect(await screen.findByText("Kế hoạch nháp cũ đã tạo.")).toBeTruthy();
    expect(await screen.findByText("Đà Lạt 2 ngày cũ")).toBeTruthy();
    expect(screen.getByTestId("legacy-general-chat-banner")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Đồng ý tạo kế hoạch" })).toBeNull();
    expect(screen.queryByTestId("narration-send")).toBeNull();

    fireEvent.press(screen.getByTestId("open-new-assistant-chat"));
    expect(navigation.push).toHaveBeenCalledWith("AssistantChat");
  });

  it("never switches a normal place_qa session to legacy just because its title says Trợ lý du lịch", async () => {
    const api = makeApi({
      getAgentSession: jest.fn().mockResolvedValue({
        agent_session_id: "place-1",
        kind: "place_qa",
        legacy_general_chat: false,
        title: "Trợ lý du lịch",
        destination_id: "da-lat",
        trip_id: null,
        status: "active",
        created_at: "2026-12-15T00:00:00Z",
        updated_at: "2026-12-15T00:00:00Z"
      })
    });
    const navigation = {
      navigate: jest.fn(),
      push: jest.fn(),
      goBack: jest.fn(),
      canGoBack: () => true,
      addListener: jest.fn(() => jest.fn())
    };
    render(
      <AuthProvider api={api}>
        <AgentSessionDetailScreen
          navigation={navigation as never}
          route={{ key: "detail-place", name: "AgentSessionDetail", params: { agentSessionId: "place-1", title: "Trợ lý du lịch" } }}
        />
      </AuthProvider>
    );

    expect(await screen.findByTestId("narration-send")).toBeTruthy();
    expect(screen.queryByTestId("legacy-general-chat-banner")).toBeNull();
  });
});
