import { cleanup, fireEvent, render, screen } from "@testing-library/react-native";

import { AgentSessionDetailScreen } from "../src/features/conversation/screens/AgentSessionDetailScreen";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

const mockApi = { listSessionMessages: jest.fn(), createSessionMessage: jest.fn() };
const mockMemoryApi = { declineMemoryProposal: jest.fn().mockResolvedValue(undefined) };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi, memoryApi: mockMemoryApi, logout: jest.fn() }) }));

afterEach(() => { cleanup(); jest.clearAllMocks(); });

it("keeps the legacy destination-only session composer usable", async () => {
  mockApi.listSessionMessages.mockResolvedValue({ has_more: false, items: [] });
  mockApi.createSessionMessage.mockResolvedValue({ agent_session_id: "session-1", citations_json: [], content: "Đã ghi nhận.", created_at: "2026-11-18T01:00:00Z", message_id: "message-1", metadata_json: {}, role: "assistant", run_id: null });
  render(<AgentSessionDetailScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "session", name: "AgentSessionDetail", params: { agentSessionId: "session-1", title: "Hội thoại cũ" } } as never} />);
  expect(await screen.findByLabelText("Tin nhắn")).toBeTruthy();
  fireEvent.changeText(screen.getByLabelText("Tin nhắn"), "Gợi ý quán cà phê?");
  fireEvent.press(screen.getByText("Gửi"));
  expect(await screen.findByText("Đã ghi nhận.")).toBeTruthy();
  expect(mockApi.createSessionMessage).toHaveBeenCalledWith("session-1", "Gợi ý quán cà phê?");
});

it("displays the proposal returned by sending a message", async () => {
  const proposal = memoryProposal();
  mockApi.listSessionMessages.mockResolvedValue({ has_more: false, items: [] });
  mockApi.createSessionMessage.mockResolvedValue({
    agent_session_id: "session-1", message_id: "message-1", content: "[Nội dung hiển thị]",
    role: "user", citations_json: [], metadata_json: {}, created_at: "2026-11-18T01:00:00Z",
    memory_suggestion: memorySuggestion(proposal)
  });
  render(<AgentSessionDetailScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "session", name: "AgentSessionDetail", params: { agentSessionId: "session-1", title: "Hội thoại" } } as never} />);
  fireEvent.changeText(await screen.findByLabelText("Tin nhắn"), proposal.source);
  fireEvent.press(screen.getByText("Gửi"));
  expect(await screen.findByText("“Tôi ăn chay”")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Bỏ qua" }));
  await screen.findByText("[Nội dung hiển thị]");
  expect(mockMemoryApi.declineMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id, expect.any(AbortSignal));
});
