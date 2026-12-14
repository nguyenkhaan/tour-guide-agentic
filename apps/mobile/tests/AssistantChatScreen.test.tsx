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
