import { act, fireEvent, render, screen } from "@testing-library/react-native";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";

import { ApiClientError } from "../src/api/client/errors";
import { createTourGuideApi, type AgentSession, type AssistantChatTurnResponse } from "../src/api/client/tourGuideApi";
import { AssistantChatScreen } from "../src/features/assistant_chat/screens/AssistantChatScreen";
import { AuthProvider } from "../src/features/auth/AuthContext";
import type { RootStackParamList } from "../src/navigation/types";
import { openTripFromAnyTab } from "../src/navigation/tripRouting";

jest.mock("../src/navigation/tripRouting", () => ({ openTripFromAnyTab: jest.fn() }));

const Stack = createNativeStackNavigator<RootStackParamList>();
const timestamp = "2026-12-14T09:00:00Z";
const session: AgentSession = {
  agent_session_id: "assistant-session", kind: "assistant_chat", status: "active", created_at: timestamp, updated_at: timestamp
};
const turn: AssistantChatTurnResponse = {
  run_id: "run-1",
  user_message: { agent_session_id: session.agent_session_id, message_id: "user-1", role: "user", content: "A question", created_at: timestamp },
  assistant_message: { agent_session_id: session.agent_session_id, message_id: "assistant-1", role: "assistant", content: "A reply", created_at: timestamp }
};

function setup(savedId?: string) {
  const api = {
    ...createTourGuideApi(),
    getAgentSession: jest.fn().mockResolvedValue(session),
    createAssistantChatSession: jest.fn().mockResolvedValue(session),
    sendAssistantChatMessage: jest.fn().mockResolvedValue(turn),
    confirmAssistantApproval: jest.fn().mockResolvedValue(undefined),
    cancelAssistantApproval: jest.fn().mockResolvedValue(undefined),
    selectAssistantTrip: jest.fn().mockResolvedValue({ selection_id: "selection-1", status: "selected", selected_trip_id: "trip-a", items: [] }),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [] }),
    updateAgentSession: jest.fn().mockResolvedValue(session),
    getDestinations: jest.fn().mockResolvedValue({ items: [] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] })
  };
  const mount = () => render(<AuthProvider api={api}>
    <NavigationContainer>
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        <Stack.Screen name="AssistantChat" component={AssistantChatScreen} initialParams={{ agentSessionId: savedId }} />
      </Stack.Navigator>
    </NavigationContainer>
  </AuthProvider>);
  return { api, mount };
}

function submit(question: string) {
  fireEvent.changeText(screen.getByTestId("assistant-chat-input"), question);
  fireEvent.press(screen.getByTestId("assistant-chat-send"));
}

it("creates only on first send, shows the pending turn and appends the saved reply", async () => {
  const { api, mount } = setup();
  let resolve: (value: AssistantChatTurnResponse) => void = () => undefined;
  api.sendAssistantChatMessage.mockReturnValueOnce(new Promise((done) => { resolve = done; }));
  mount();
  expect(screen.getByText("Chào bạn!")).toBeTruthy();
  expect(screen.getByTestId("assistant-chat-input").props.maxLength).toBe(2000);
  expect(api.createAssistantChatSession).not.toHaveBeenCalled();
  submit("  A question  ");
  expect(screen.getByText("A question")).toBeTruthy();
  expect(screen.getByText("Đang soạn câu trả lời…")).toBeTruthy();
  await act(async () => { resolve(turn); });
  expect(await screen.findByText("A reply")).toBeTruthy();
  expect(screen.queryByText("Đang soạn câu trả lời…")).toBeNull();
  expect(api.createAssistantChatSession).toHaveBeenCalledTimes(1);
  expect(api.sendAssistantChatMessage).toHaveBeenCalledWith(session.agent_session_id, {
    content: "A question", client_turn_id: expect.stringMatching(/^[a-z0-9-]{8,64}$/)
  });
  fireEvent.press(screen.getByTestId("assistant-chat-new"));
  expect(await screen.findByText("Chào bạn!")).toBeTruthy();
  expect(api.createAssistantChatSession).toHaveBeenCalledTimes(1);
});

it("retries with the same turn ID and does not create another session", async () => {
  const { api, mount } = setup();
  api.sendAssistantChatMessage.mockRejectedValueOnce(new ApiClientError("unavailable", "retry", 503));
  mount();
  submit("A question");
  fireEvent.press(await screen.findByTestId("assistant-chat-retry"));
  expect(await screen.findByText("A reply")).toBeTruthy();
  expect(api.createAssistantChatSession).toHaveBeenCalledTimes(1);
  expect(api.sendAssistantChatMessage.mock.calls).toHaveLength(2);
  expect(api.sendAssistantChatMessage.mock.calls[1]).toEqual(api.sendAssistantChatMessage.mock.calls[0]);
});

it("loads an archived transcript and restores the same session before sending", async () => {
  const { api, mount } = setup(session.agent_session_id);
  api.getAgentSession.mockResolvedValue({ ...session, status: "archived", title: "Saved chat" });
  api.listSessionMessages.mockResolvedValue({ items: [turn.assistant_message] });
  mount();
  expect(await screen.findByText("Saved chat")).toBeTruthy();
  expect(screen.getByText("A reply")).toBeTruthy();
  expect(screen.queryByTestId("assistant-chat-composer")).toBeNull();
  fireEvent.press(screen.getByTestId("assistant-chat-restore"));
  expect(await screen.findByTestId("assistant-chat-composer")).toBeTruthy();
  expect(api.updateAgentSession).toHaveBeenCalledWith(session.agent_session_id, { status: "active" });
  expect(api.createAssistantChatSession).not.toHaveBeenCalled();
});

it("renders grounded citation badges on the assistant bubble", async () => {
  const { api, mount } = setup();
  api.sendAssistantChatMessage.mockResolvedValueOnce({
    ...turn,
    assistant_message: {
      ...turn.assistant_message,
      citations_json: [{ section: "Lịch sử ga", quote: "Ga hoàn thành năm 1938." }]
    }
  });
  mount();
  submit("Ga Đà Lạt hoàn thành năm nào?");
  expect(await screen.findByText("[1] Lịch sử ga")).toBeTruthy();
});

it("renders clickable draft plan cards and opens the owned trip", async () => {
  const { api, mount } = setup();
  const plan = {
    trip_id: "40e7c239-6a92-4d66-9acb-6d1cbff0ed9a",
    title: "Kế hoạch Nha Trang",
    destination_id: "nha-trang",
    status: "draft" as const,
    itinerary_confirmation: "draft" as const,
    created_at: timestamp,
    start_date: "2026-12-20",
    end_date: "2026-12-21",
    budget_total_vnd: 5_000_000,
    day_count: 2,
    stop_count: 3,
    is_deleted: false,
    preview_stops: []
  };
  api.sendAssistantChatMessage.mockResolvedValueOnce({
    ...turn,
    assistant_message: { ...turn.assistant_message, created_plans: [plan] }
  });
  const openTrip = openTripFromAnyTab as jest.Mock;
  openTrip.mockClear();
  mount();
  submit("Lập kế hoạch đi Nha Trang");
  expect(await screen.findByTestId("assistant-chat-created-plans")).toBeTruthy();
  const card = await screen.findByTestId(`chat-plan-card-${plan.trip_id}`);
  expect(card).toHaveAccessibleName(/Mở kế hoạch/);
  fireEvent.press(card);
  expect(openTrip).toHaveBeenCalledWith(expect.anything(), plan.trip_id);
});

it("exposes the standardized approval client entrypoints", () => {
  const { api } = setup();
  expect(typeof (api as { confirmAssistantApproval?: unknown }).confirmAssistantApproval).toBe("function");
  expect(typeof (api as { cancelAssistantApproval?: unknown }).cancelAssistantApproval).toBe("function");
  expect(typeof (api as { selectAssistantTrip?: unknown }).selectAssistantTrip).toBe("function");
});

const approval = {
  approval_id: "approval-create-1",
  action_type: "create_itinerary" as const,
  status: "pending" as const,
  title: "Xác nhận lịch trình Đà Lạt",
  summary: "Bản nháp 2 ngày đã sẵn sàng để lưu.",
  references: { destination_id: "da-lat", trip_id: null, expected_version: null, memory_proposal_id: null },
  itinerary_preview: {
    days: [{
      day_number: 1,
      date: "2026-12-20",
      slots: [{
        slot_id: "day-1-slot-1",
        poi_id: "da-lat:poi:002",
        poi_name: "Ga Đà Lạt",
        destination_id: "da-lat",
        start_time: "08:30:00",
        end_time: "10:00:00",
        cost_vnd: 850000,
        cost_source: "synthetic-source",
        price_status: "unverified",
        opening_hours_status: "unverified"
      }]
    }],
    costs: { total_cost_vnd: 850000, unverified_cost_vnd: 850000, has_incomplete_budget: false, has_unverified_cost: true },
    warnings: ["lodging_hours_unverified"],
    review_findings: ["Khoảng cách di chuyển đã được kiểm tra."]
  },
  adjustment_preview: null,
  memory_preview: null,
  expires_at: timestamp
};

function turnWith(assistant: Record<string, unknown>): AssistantChatTurnResponse {
  return {
    ...turn,
    assistant_message: { ...turn.assistant_message, ...assistant }
  } as unknown as AssistantChatTurnResponse;
}

it("renders a pending approval card and confirms with a single-use idempotency key", async () => {
  const { api, mount } = setup();
  api.sendAssistantChatMessage.mockResolvedValueOnce(turnWith({ approval_requests: [approval] }));
  api.confirmAssistantApproval.mockResolvedValueOnce({
    approval: { ...approval, status: "approved", summary: "Lịch trình Đà Lạt đã được lưu." },
    created_plans: [{
      trip_id: "40e7c239-6a92-4d66-9acb-6d1cbff0ed9a", title: "Đà Lạt 2 ngày",
      destination_id: "da-lat", status: "draft", itinerary_confirmation: "draft", created_at: timestamp,
      start_date: "2026-12-20", end_date: "2026-12-21", budget_total_vnd: 850000,
      day_count: 2, stop_count: 1, is_deleted: false, preview_stops: []
    }]
  });
  mount();
  submit("Lập kế hoạch Đà Lạt");

  expect(await screen.findByTestId("assistant-approval-confirm-approval-create-1")).toBeTruthy();
  expect(screen.getByText("Xác nhận lịch trình Đà Lạt")).toBeTruthy();
  expect(screen.getAllByText(/850\.000|850,000/).length).toBeGreaterThan(0);
  fireEvent.press(screen.getByTestId("assistant-approval-confirm-approval-create-1"));

  expect(api.confirmAssistantApproval).toHaveBeenCalledWith(
    session.agent_session_id,
    "approval-create-1",
    { idempotency_key: expect.stringMatching(/^[a-z0-9-]{8,64}$/), consent_to_sensitive_storage: false }
  );
  expect(await screen.findByText("Lịch trình Đà Lạt đã được lưu.")).toBeTruthy();
  expect(screen.getByText(/Đề xuất đã được phê duyệt/)).toBeTruthy();
  expect(screen.getByText("Chuyến đi đã được phê duyệt")).toBeTruthy();
  expect(screen.getByTestId("chat-plan-card-40e7c239-6a92-4d66-9acb-6d1cbff0ed9a")).toBeTruthy();
});

it("renders trip-selection chips and binds the chosen owned trip to the session", async () => {
  const { api, mount } = setup();
  const selection = {
    selection_id: "selection-1",
    status: "active" as const,
    selected_trip_id: null,
    items: [
      { trip_id: "trip-a", title: "Đà Lạt cuối tuần", destination_id: "da-lat", start_date: "2026-12-20", end_date: "2026-12-21", status: "draft" },
      { trip_id: "trip-b", title: "Nha Trang", destination_id: "nha-trang", start_date: "2027-01-02", end_date: "2027-01-04", status: "draft" }
    ]
  };
  api.sendAssistantChatMessage.mockResolvedValueOnce(turnWith({ trip_selection: selection }));
  mount();
  submit("Tôi có những chuyến đi nào?");

  expect(await screen.findByTestId("assistant-trip-select-trip-a")).toBeTruthy();
  expect(screen.getByText("Đà Lạt cuối tuần")).toBeTruthy();
  expect(screen.getByText("Nha Trang")).toBeTruthy();
  fireEvent.press(screen.getByTestId("assistant-trip-select-trip-a"));

  const call = (api.selectAssistantTrip as jest.Mock).mock.calls[0];
  expect(call[0]).toBe(session.agent_session_id);
  expect(call.flat(Infinity)).toEqual(expect.arrayContaining(["selection-1", "trip-a"]));
  expect(await screen.findByText(/Đang hoạt động|Đã chọn/)).toBeTruthy();
});

it("shows a 409 conflict inline without hiding the approval card", async () => {
  const { api, mount } = setup();
  api.sendAssistantChatMessage.mockResolvedValueOnce(turnWith({ approval_requests: [approval] }));
  api.confirmAssistantApproval.mockRejectedValueOnce(new ApiClientError("conflict", "stale version", 409));
  mount();
  submit("Lập kế hoạch Đà Lạt");
  fireEvent.press(await screen.findByTestId("assistant-approval-confirm-approval-create-1"));

  expect(await screen.findByText(/xung đột|thay đổi|409/i)).toBeTruthy();
  expect(screen.getByTestId("assistant-approval-confirm-approval-create-1")).toBeTruthy();
});
