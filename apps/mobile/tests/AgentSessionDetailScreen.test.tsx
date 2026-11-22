import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { AgentSessionDetailScreen } from "../src/features/conversation/screens/AgentSessionDetailScreen";

const mockApi = { getDestinations: jest.fn(), getDestinationPois: jest.fn(), getAgentSession: jest.fn(), listSessionMessages: jest.fn(), startNarrationRun: jest.fn(), createSessionMessage: jest.fn() };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi, logout: jest.fn() }) }));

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
