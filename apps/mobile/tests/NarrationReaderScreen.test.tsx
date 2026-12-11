import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { ApiClientError } from "../src/api/client/errors";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { NarrationReaderScreen } from "../src/features/guide/screens/NarrationReaderScreen";
import type { NarrationResponse } from "../src/api/client/tourGuideApi";
import * as Speech from "expo-speech";

jest.mock("expo-speech", () => ({ speak: jest.fn(), stop: jest.fn().mockResolvedValue(undefined), getAvailableVoicesAsync: jest.fn().mockResolvedValue([{ identifier: "vi-reader", name: "Giọng Việt kiểm thử", language: "vi-VN", quality: "Default" }]) }));

afterEach(() => { cleanup(); jest.clearAllMocks(); });
const response: NarrationResponse = {
  run_id: "run-1", destination_id: "da-lat", language: "vi", status: "completed",
  answer: "Nội dung đã kiểm chứng.", citations: [{ chunk_id: "chunk-1", doc_id: "doc-1", section: "Lịch sử", quote: "Bằng chứng thử nghiệm", source_url: "https://example.com/history", source_type: "knowledge" }],
  insufficient_evidence: false, retryable: false, progress: [], poi_ids: ["da-lat:poi:002"], clarification_options: []
};
const done = (result = response) => ({ run_id: "job-1", status: "completed", result });
function fixture() {
  return {
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    createAgentSession: jest.fn().mockResolvedValue({ agent_session_id: "session-1" }),
    startNarrationRun: jest.fn().mockResolvedValue(done()),
    getNarrationRun: jest.fn().mockResolvedValue(done())
  };
}
function mount(api = fixture()) {
  const navigate = jest.fn();
  render(<AuthProvider api={api as never}><NarrationReaderScreen navigation={{ navigate, goBack: jest.fn() } as never} route={{ key: "reader", name: "NarrationReader", params: { destinationId: "da-lat", poiId: "da-lat:poi:002", title: "Ga Đà Lạt" } } as never} /></AuthProvider>);
  return { api, navigate };
}

it("generates only on request, shows verified sources and continues the same conversation", async () => {
  const { api, navigate } = mount();
  expect(api.createAgentSession).not.toHaveBeenCalled();
  expect(api.startNarrationRun).not.toHaveBeenCalled();
  expect(Speech.speak).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  expect(await screen.findByText(response.answer!)).toBeTruthy();
  expect(screen.getByLabelText("Mở nguồn 1: Lịch sử")).toBeTruthy();
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledWith(response.answer, expect.objectContaining({ language: "vi-VN" })));
  expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ destination_id: "da-lat", poi_id: "da-lat:poi:002", mode: "short", language: "vi", intent: "knowledge", agent_session_id: "session-1" }));
  fireEvent.press(screen.getByText("Hỏi thêm về Ga Đà Lạt"));
  expect(navigate).toHaveBeenCalledWith("NarrationChat", expect.objectContaining({ agentSessionId: "session-1", poiId: "da-lat:poi:002" }));
});

it("keeps short/detailed and languages separate and reuses completed content", async () => {
  const { api } = mount();
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  await screen.findByText(response.answer!);
  fireEvent.press(screen.getByText("Chi tiết"));
  expect(screen.queryByText(response.answer!)).toBeNull();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
  fireEvent.press(screen.getByText("English"));
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  await screen.findByText(response.answer!);
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ mode: "detailed", language: "en" }));
  fireEvent.press(screen.getByText("Tiếng Việt"));
  fireEvent.press(screen.getByText("Ngắn"));
  expect(screen.getByText(response.answer!)).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(2);
});

it("does not publish old claims or sources for no-answer or technical failure", async () => {
  const api = fixture();
  api.startNarrationRun.mockResolvedValueOnce(done({ ...response, status: "insufficient_evidence", answer: "Không đủ bằng chứng.", citations: [], insufficient_evidence: true }));
  mount(api);
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  expect(await screen.findByText("Không đủ bằng chứng.")).toBeTruthy();
  expect(screen.queryByLabelText("Mở nguồn 1: Lịch sử")).toBeNull();
  fireEvent.press(screen.getByText("Chi tiết"));
  api.startNarrationRun.mockResolvedValueOnce(done({ ...response, status: "generation_failed", answer: null, citations: [] }));
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.queryByText(response.answer!)).toBeNull();
  expect(screen.queryByLabelText("Mở nguồn 1: Lịch sử")).toBeNull();
});

it("resumes the same job after a polling network failure, without another POST", async () => {
  const api = fixture();
  api.startNarrationRun.mockResolvedValueOnce({ run_id: "job-1", status: "running", result: null } as never);
  api.getNarrationRun.mockRejectedValueOnce(new ApiClientError("unavailable", "Offline")).mockResolvedValueOnce(done());
  mount(api);
  await act(async () => { fireEvent.press(screen.getByText("Tạo thuyết minh")); });
  await screen.findByRole("alert", {}, { timeout: 3000 });
  fireEvent.press(screen.getByText("Thử lại thuyết minh"));
  await screen.findByText(response.answer!);
  expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
  expect(api.getNarrationRun).toHaveBeenLastCalledWith("job-1", "da-lat");
  await waitFor(() => expect(api.createAgentSession).toHaveBeenCalledTimes(1));
});


it("does not read a result whose language differs from the selected language", async () => {
  const api = fixture();
  api.startNarrationRun.mockResolvedValueOnce(done({ ...response, language: "en", answer: "English response." }));
  mount(api);
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  expect(await screen.findByText("English response.")).toBeTruthy();
  expect(screen.queryByTestId("narration-player")).toBeNull();
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(Speech.speak).not.toHaveBeenCalled();
});

it("shows a specific timeout and starts a fresh turn after a terminal failure", async () => {
  const api = fixture();
  api.startNarrationRun.mockResolvedValueOnce(done({ ...response, status: "provider_unavailable", error_code: "timeout", answer: null, citations: [], retryable: true }));
  mount(api);
  fireEvent.press(screen.getByText("Chi tiết"));
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  expect(await screen.findByText("Tạo thuyết minh quá thời gian chờ. Bạn có thể thử lại.")).toBeTruthy();
  expect(Speech.speak).not.toHaveBeenCalled();
  expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ mode: "detailed" }));
  fireEvent.press(screen.getByText("Thử lại thuyết minh"));
  expect(await screen.findByText(response.answer!)).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(2);
  expect(api.startNarrationRun.mock.calls[1][0].client_turn_id).not.toBe(api.startNarrationRun.mock.calls[0][0].client_turn_id);
});

it("keeps rate and separate language voices across modes without autoplaying cached content", async () => {
  const voices = [
    { identifier: "vi-reader", name: "Giọng Việt kiểm thử", language: "vi-VN", quality: "Default" as Speech.VoiceQuality },
    { identifier: "en-reader", name: "English test voice", language: "en-US", quality: "Default" as Speech.VoiceQuality }
  ];
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue(voices);
  const api = fixture();
  api.startNarrationRun.mockResolvedValueOnce(done()).mockResolvedValueOnce(done({ ...response, language: "en", answer: "Verified English answer." })).mockResolvedValueOnce(done({ ...response, run_id: "detailed", answer: "Bài chi tiết." }));
  mount(api);
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledTimes(1));
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  fireEvent.press(screen.getByText("Giọng Việt kiểm thử"));
  fireEvent.press(screen.getByLabelText("Tốc độ 1.25x"));
  fireEvent.press(screen.getByText("Xong"));
  fireEvent.press(screen.getByText("English"));
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledTimes(2));
  expect(jest.mocked(Speech.speak).mock.calls.at(-1)![1]).toEqual(expect.objectContaining({ rate: 1.25, voice: "en-reader" }));
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  fireEvent.press(screen.getByText("English test voice"));
  fireEvent.press(screen.getByLabelText("Tốc độ 1.5x"));
  fireEvent.press(screen.getByText("Xong"));
  fireEvent.press(screen.getByText("Tiếng Việt"));
  await act(async () => { await Promise.resolve(); });
  expect(Speech.speak).toHaveBeenCalledTimes(2);
  expect(screen.getByText("1.5x · Giọng Việt kiểm thử")).toBeTruthy();
  fireEvent.press(screen.getByText("Chi tiết"));
  fireEvent.press(screen.getByText("Tạo thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledTimes(3));
  expect(jest.mocked(Speech.speak).mock.calls.at(-1)![1]).toEqual(expect.objectContaining({ rate: 1.5, voice: "vi-reader" }));
});
