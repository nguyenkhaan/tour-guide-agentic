import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { AgentSessionDetailScreen } from "../src/features/conversation/screens/AgentSessionDetailScreen";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

const mockApi = { getDestinations: jest.fn(), getDestinationPois: jest.fn(), getAgentSession: jest.fn(), listSessionMessages: jest.fn(), startNarrationRun: jest.fn(), createSessionMessage: jest.fn() };
const mockMemoryApi = { declineMemoryProposal: jest.fn().mockResolvedValue(undefined) };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi, memoryApi: mockMemoryApi, logout: jest.fn() }) }));

afterEach(() => { cleanup(); jest.clearAllMocks(); });

it("routes a legacy destination session through the verified RAG assistant", async () => {
  mockApi.getDestinations.mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat" }] });
  mockApi.getDestinationPois.mockResolvedValue({ items: [] });
  mockApi.getAgentSession.mockResolvedValue({ agent_session_id: "session-1", destination_id: "da-lat", status: "active" });
  mockApi.listSessionMessages.mockResolvedValue({ has_more: false, items: [] });
  mockApi.startNarrationRun.mockResolvedValue({ run_id: "run-1", status: "completed", result: { status: "needs_clarification", language: "vi", answer: "Bạn muốn hỏi địa điểm nào?", citations: [], poi_ids: [], clarification_options: [] } });
  render(<AgentSessionDetailScreen navigation={{ goBack: jest.fn(), navigate: jest.fn() } as never} route={{ key: "session", name: "AgentSessionDetail", params: { agentSessionId: "session-1", title: "Hội thoại cũ" } } as never} />);
  await waitFor(() => expect(mockApi.listSessionMessages).toHaveBeenCalled());
  fireEvent.changeText(screen.getByLabelText("Câu hỏi về địa điểm"), "Kiến trúc của nó thế nào?");
  fireEvent.press(screen.getByTestId("narration-send"));
  expect(await screen.findByText("Bạn muốn hỏi địa điểm nào?")).toBeTruthy();
  expect(mockApi.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ agent_session_id: "session-1", destination_id: "da-lat", language: "auto" }));
  expect(mockApi.createSessionMessage).not.toHaveBeenCalled();
});

it("displays the proposal returned by sending a message", async () => {
  const proposal = memoryProposal();
  mockApi.getDestinations.mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat" }] });
  mockApi.getDestinationPois.mockResolvedValue({ items: [] });
  mockApi.getAgentSession.mockResolvedValue({ agent_session_id: "session-1", destination_id: "da-lat", status: "active" });
  mockApi.listSessionMessages.mockResolvedValueOnce({ has_more: false, items: [] }).mockResolvedValue({
    has_more: false, items: [{ message_id: "message-1", content: "[Nội dung hiển thị]", role: "user" }]
  });
  mockApi.startNarrationRun.mockResolvedValue({
    run_id: "run-1", status: "completed",
    result: { status: "completed", language: "vi", answer: null, poi_ids: [] },
    memory_suggestion: memorySuggestion(proposal)
  });
  render(<AgentSessionDetailScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "session", name: "AgentSessionDetail", params: { agentSessionId: "session-1", title: "Hội thoại" } } as never} />);
  await waitFor(() => expect(mockApi.listSessionMessages).toHaveBeenCalled());
  fireEvent.changeText(screen.getByLabelText("Câu hỏi về địa điểm"), proposal.source);
  fireEvent.press(screen.getByTestId("narration-send"));
  expect(await screen.findByText("“Tôi ăn chay”")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Không lưu" }));
  await screen.findByText("[Nội dung hiển thị]");
  expect(mockMemoryApi.declineMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id, expect.any(AbortSignal));
  expect(mockApi.createSessionMessage).not.toHaveBeenCalled();
});
