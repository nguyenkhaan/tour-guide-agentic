import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { TripAssistantScreen } from "../src/features/conversation/screens/TripAssistantScreen";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

jest.mock("../src/features/guide/narrationLocation", () => {
  const actual = jest.requireActual("../src/features/guide/narrationLocation");
  return { ...actual, nearbyPois: jest.fn(), nearbyPoiIds: jest.fn() };
});
afterEach(() => { cleanup(); jest.restoreAllMocks(); });

function fixture() {
  const session = { agent_session_id: "older-session", destination_id: "da-lat", trip_id: "trip-1", status: "active", updated_at: "2026-11-22T00:00:00Z" };
  return {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    getAgentSession: jest.fn().mockResolvedValue(session),
    listTripAssistantSessions: jest.fn().mockResolvedValue({ items: [session] }),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [], has_more: false }),
    createTripAssistantSession: jest.fn().mockResolvedValue(session),
    startNarrationRun: jest.fn().mockResolvedValue({ run_id: "job-1", destination_id: "da-lat", status: "completed", result: { status: "needs_clarification", language: "vi", answer: "Bạn muốn hỏi địa điểm nào?", citations: [], poi_ids: [], clarification_options: [] } }),
    getNarrationRun: jest.fn(),
    sendTripAssistantMessage: jest.fn()
  };
}

function show(api = fixture(), agentSessionId?: string) {
  render(<AuthProvider api={api as never}><TripAssistantScreen navigation={{ goBack: jest.fn(), navigate: jest.fn(), getParent: jest.fn() } as never} route={{ key: "assistant", name: "TripAssistant", params: { tripId: "trip-1", destinationId: "da-lat", agentSessionId } } as never} /></AuthProvider>);
  return api;
}

it("uses the selected trip session with the same verified narration API", async () => {
  const api = show(fixture(), "older-session");
  await waitFor(() => expect(api.listSessionMessages).toHaveBeenCalledWith("older-session", { limit: 100 }));
  fireEvent.changeText(screen.getByLabelText("Câu hỏi về địa điểm"), "Ga Đà Lạt được xây dựng khi nào?");
  fireEvent.press(screen.getByTestId("narration-send"));
  expect(await screen.findByText("Bạn muốn hỏi địa điểm nào?")).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ agent_session_id: "older-session", question: "Ga Đà Lạt được xây dựng khi nào?", intent: "knowledge" }));
  expect(api.sendTripAssistantMessage).not.toHaveBeenCalled();
  expect(screen.queryByText("Mở lịch trình để kiểm tra")).toBeNull();
});

it("does not create an empty trip session just by opening the assistant", async () => {
  const api = fixture(); api.listTripAssistantSessions.mockResolvedValue({ items: [] });
  show(api);
  await screen.findByText("Bạn muốn khám phá điều gì?");
  expect(api.createTripAssistantSession).not.toHaveBeenCalled();
});

it("does not read history when the selected session belongs to a different trip", async () => {
  const api = fixture(); api.getAgentSession.mockResolvedValue({ agent_session_id: "other", trip_id: "trip-2" });
  show(api, "other");
  expect(await screen.findByText(/Chưa kết nối được dịch vụ trả lời/)).toBeTruthy();
  expect(api.listSessionMessages).not.toHaveBeenCalled();
  expect(api.startNarrationRun).not.toHaveBeenCalled();
});

it("shows an assistant-turn proposal even when the provider cannot answer the rest of the message", async () => {
  const proposal = memoryProposal({ trip_id: "trip-1", trip_version: 3, available_actions: ["save", "trip_only", "discard"] });
  const api = fixture();
  api.startNarrationRun.mockResolvedValue({
    run_id: "job-1", destination_id: "da-lat", status: "failed",
    result: { status: "provider_unavailable", language: "vi", answer: null },
    memory_suggestion: memorySuggestion(proposal)
  });
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(new Response("{}", { status: 201, headers: { "content-type": "application/json" } }));
  show(api, "older-session");
  await waitFor(() => expect(api.listSessionMessages).toHaveBeenCalled());
  fireEvent.changeText(screen.getByLabelText("Câu hỏi về địa điểm"), proposal.source);
  fireEvent.press(screen.getByTestId("narration-send"));
  expect(await screen.findByText("“Tôi ăn chay”")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Đồng ý lưu" }));
  await screen.findByText("Đã lưu sở thích.");
  const decisions = fetchSpy.mock.calls.map(([request]) => request as Request)
    .filter((request) => new URL(request.url).pathname === `/api/memory/proposals/${proposal.proposal_id}/confirm`);
  expect(decisions.map((request) => request.method)).toEqual(["POST"]);
  expect(await decisions[0].json()).toEqual({ consent_to_sensitive_storage: false });
  expect(api.sendTripAssistantMessage).not.toHaveBeenCalled();
});
