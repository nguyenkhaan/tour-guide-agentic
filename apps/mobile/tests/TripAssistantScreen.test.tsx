import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { AgentSession, MessagePage, TripAssistantMessageResponse } from "../src/api/client/tourGuideApi";
import { TripAssistantScreen } from "../src/features/conversation/screens/TripAssistantScreen";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

const mockApi = {
  listTripAssistantSessions: jest.fn(),
  createTripAssistantSession: jest.fn(),
  listTripAssistantMessages: jest.fn(),
  sendTripAssistantMessage: jest.fn()
};
const mockMemoryApi = { confirmMemoryProposal: jest.fn().mockResolvedValue({}) };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi, memoryApi: mockMemoryApi }) }));

afterEach(() => { cleanup(); jest.clearAllMocks(); });

const session = (overrides: Partial<AgentSession> = {}): AgentSession => ({
  agent_session_id: "session-1",
  archived_at: null,
  created_at: "2026-11-18T00:00:00Z",
  destination_id: "da-lat",
  status: "active",
  summary: null,
  title: "Trợ lý Đà Lạt",
  trip_id: "trip-1",
  updated_at: "2026-11-18T00:00:00Z",
  ...overrides
});

const messages: MessagePage = { has_more: false, items: [{ agent_session_id: "session-1", citations_json: [], content: "Bạn có thể hỏi về lịch trình.", created_at: "2026-11-18T01:00:00Z", message_id: "message-1", metadata_json: {}, role: "assistant", run_id: null }] };

const response: TripAssistantMessageResponse = {
  assistant_message: { agent_session_id: "session-1", citations_json: [], content: "Ngày mai nên đi sớm để tránh đông.", created_at: "2026-11-18T01:01:00Z", message_id: "message-3", metadata_json: {}, role: "assistant", run_id: null },
  citations: [{ doc_id: "doc-1", section: "Lịch trình" }],
  progress: ["retrieving", "responding"],
  retryable: false,
  status: "completed",
  user_message: { agent_session_id: "session-1", citations_json: [], content: "Ngày mai nên đi đâu?", created_at: "2026-11-18T01:00:30Z", message_id: "message-2", metadata_json: {}, role: "user", run_id: null }
};

function renderAssistant() {
  const navigation = { goBack: jest.fn(), navigate: jest.fn() };
  render(<TripAssistantScreen navigation={navigation as never} route={{ key: "assistant", name: "TripAssistant", params: { tripId: "trip-1", destinationId: "da-lat" } } as never} />);
  return navigation;
}

it("reuses only the latest session belonging to the same trip and preserves context on send", async () => {
  mockApi.listTripAssistantSessions.mockResolvedValue({ items: [session({ agent_session_id: "other-trip", trip_id: "trip-2" }), session()] });
  mockApi.listTripAssistantMessages.mockResolvedValue(messages);
  mockApi.sendTripAssistantMessage.mockResolvedValue(response);
  renderAssistant();
  expect(await screen.findByText("Bạn có thể hỏi về lịch trình.")).toBeTruthy();
  fireEvent.changeText(screen.getByLabelText("Tin nhắn cho trợ lý chuyến đi"), "Ngày mai nên đi đâu?");
  fireEvent.press(screen.getByTestId("trip-assistant-send"));
  await waitFor(() => expect(mockApi.sendTripAssistantMessage).toHaveBeenCalledWith("trip-1", "session-1", { content: "Ngày mai nên đi đâu?", language: "vi" }));
  expect(await screen.findByText("Ngày mai nên đi sớm để tránh đông.")).toBeTruthy();
  expect(mockApi.createTripAssistantSession).not.toHaveBeenCalled();
});

it("creates a new persisted session and shows provider unavailable without fake assistant text", async () => {
  mockApi.listTripAssistantSessions.mockResolvedValue({ items: [] });
  mockApi.createTripAssistantSession.mockResolvedValue(session({ agent_session_id: "session-2", title: "Phiên mới" }));
  mockApi.listTripAssistantMessages.mockResolvedValue({ has_more: false, items: [] });
  mockApi.sendTripAssistantMessage.mockResolvedValue({ ...response, assistant_message: null, retryable: true, status: "provider_unavailable" });
  renderAssistant();
  expect(await screen.findByText("Hỏi bất cứ điều gì về lịch trình")).toBeTruthy();
  expect(mockApi.createTripAssistantSession).toHaveBeenCalledWith("trip-1", { destination_id: "da-lat", title: "Trợ lý Đà Lạt" });
  fireEvent.press(screen.getByTestId("trip-assistant-new-session"));
  await waitFor(() => expect(mockApi.createTripAssistantSession).toHaveBeenCalledWith("trip-1", { destination_id: "da-lat", title: "Phiên mới · Đà Lạt" }));
});

it("shows an assistant-turn proposal even when the provider cannot answer the rest of the message", async () => {
  const proposal = memoryProposal({ trip_id: "trip-1", trip_version: 3, available_actions: ["save", "trip_only", "discard"] });
  mockApi.listTripAssistantSessions.mockResolvedValue({ items: [session()] });
  mockApi.listTripAssistantMessages.mockResolvedValue(messages);
  mockApi.sendTripAssistantMessage.mockResolvedValue({
    ...response, assistant_message: null, status: "provider_unavailable", memory_suggestion: memorySuggestion(proposal)
  });
  renderAssistant();
  await screen.findByText("Bạn có thể hỏi về lịch trình.");
  fireEvent.changeText(screen.getByLabelText("Tin nhắn cho trợ lý chuyến đi"), proposal.source);
  fireEvent.press(screen.getByTestId("trip-assistant-send"));
  expect(await screen.findByText("“Tôi ăn chay”")).toBeTruthy();
  expect(mockMemoryApi.confirmMemoryProposal).not.toHaveBeenCalled();
  fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));
  await waitFor(() => expect(mockMemoryApi.confirmMemoryProposal).toHaveBeenCalledWith(
    proposal.proposal_id, { consent_to_sensitive_storage: false }, expect.any(AbortSignal)
  ));
});
