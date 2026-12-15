import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { FlatList, Keyboard, KeyboardAvoidingView, Linking, Platform } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ApiClientError } from "../src/api/client/errors";
import type { AgentSession, DestinationPoiSummary, Message, NarrationResponse, NarrationRunResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { formatNarrationCitations, NarrationSources, narrationCitations } from "../src/features/guide/components/NarrationSources";
import { nearbyPois } from "../src/features/guide/narrationLocation";
import { NarrationConversation } from "../src/features/guide/screens/NarrationChatScreen";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

jest.mock("../src/features/guide/narrationLocation", () => {
  const actual = jest.requireActual("../src/features/guide/narrationLocation");
  return { ...actual, nearbyPois: jest.fn(), nearbyPoiIds: jest.fn() };
});
jest.mock("react-native-safe-area-context", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  return require("react-native-safe-area-context/jest/mock").default;
});
afterEach(() => { cleanup(); jest.clearAllMocks(); });

const session: AgentSession = { agent_session_id: "session-1", destination_id: "da-lat", trip_id: null, kind: "place_qa", legacy_general_chat: false, title: "Hỏi đáp", summary: null, status: "active", created_at: "2026-11-22T00:00:00Z", updated_at: "2026-11-22T00:00:00Z", archived_at: null };
const source = { chunk_id: "da-lat:chunk:1", doc_id: "da-lat:doc:ga:vi", section: "Lịch sử", quote: "Ga hoàn thành năm 1938.", source_url: "https://example.com/history", source_type: "knowledge" as const };
const answer: NarrationResponse = { destination_id: "da-lat", language: "vi", run_id: "run-1", status: "completed", answer: "Ga Đà Lạt hoàn thành năm 1938.", citations: [source], poi_ids: ["da-lat:poi:002"], clarification_options: [], insufficient_evidence: false, retryable: false, progress: [{ stage: "retrieving" }, { stage: "generating" }, { stage: "checking_citation" }, { stage: "responding" }] };
const message: Message = { agent_session_id: "session-1", message_id: "message-1", role: "assistant", content: answer.answer!, citations_json: [source], metadata_json: {}, run_id: "run-1", created_at: "2026-11-22T00:00:00Z" };
const poi = { poi_id: "da-lat:poi:002", destination_id: "da-lat", name_vi: "Ga Đà Lạt", name_en: "Da Lat Station", lat: 11.94, lon: 108.45 } as DestinationPoiSummary;
const run = (result = answer): NarrationRunResponse => ({ run_id: "job-1", destination_id: "da-lat", status: "completed", current_stage: "responding", progress: result.progress, result });

function apiFixture() {
  return {
    getDestinations: jest.fn().mockResolvedValue({ items: [
      { destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", timezone: "Asia/Ho_Chi_Minh", data_version: "v1" },
      { destination_id: "nha-trang", name_vi: "Nha Trang", name_en: "Nha Trang", timezone: "Asia/Ho_Chi_Minh", data_version: "v1" }
    ] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [poi] }),
    createAgentSession: jest.fn().mockResolvedValue(session),
    getAgentSession: jest.fn().mockResolvedValue(session),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [message], has_more: false, next_cursor: null }),
    startNarrationRun: jest.fn().mockResolvedValue(run()),
    getNarrationRun: jest.fn().mockResolvedValue(run()),
    createSessionMessage: jest.fn(),
    narrate: jest.fn()
  };
}

function show(api = apiFixture(), options: Parameters<typeof NarrationConversation>[0]["options"] = { destinationId: "da-lat" }, onNew = jest.fn(), memoryApi?: Parameters<typeof AuthProvider>[0]["memoryApi"]) {
  render(<AuthProvider api={api as never} memoryApi={memoryApi}><NarrationConversation options={options} onBack={jest.fn()} onNew={onNew} /></AuthProvider>);
  return api;
}

async function ask(text = "Ga Đà Lạt hoàn thành năm nào?") {
  fireEvent.changeText(await screen.findByLabelText("Câu hỏi về địa điểm"), text);
  await waitFor(() => expect(screen.getByTestId("narration-send").props.accessibilityState.disabled).toBe(false));
  fireEvent.press(screen.getByTestId("narration-send"));
}

async function scope() { fireEvent.press(await screen.findByLabelText(/^Đổi ngữ cảnh:/)); }

it("shows saved plan metrics and the shared stop strip without plans-list controls", async () => {
  const api = apiFixture();
  api.listSessionMessages.mockResolvedValue({ items: [{
    ...message,
    created_plans: [{
      trip_id: "draft-trip", destination_id: "da-lat", title: "Chuyến đi thử",
      status: "draft", created_at: session.created_at, day_count: 2, stop_count: 3,
      preview_stops: [{ slot_id: "visit-1", poi_name: "Ga Đà Lạt", completed: true }]
    }]
  }], has_more: false, next_cursor: null });
  show(api, { destinationId: "da-lat", agentSessionId: "session-1", chatIntent: "auto" });

  expect(await screen.findByTestId("chat-plan-card-draft-trip")).toBeTruthy();
  expect(screen.getByText(/2 ngày · 3 điểm dừng/)).toBeTruthy();
  expect(screen.getByLabelText("Điểm dừng: Ga Đà Lạt")).toBeTruthy();
  expect(screen.queryByLabelText(/Đổi tên kế hoạch/)).toBeNull();
  expect(screen.queryByRole("checkbox")).toBeNull();
});

it("puts the composer first, creates a session on first send and opens only server sources", async () => {
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  const api = show();
  await screen.findByText("Bạn muốn khám phá điều gì?");
  expect(api.createAgentSession).not.toHaveBeenCalled();
  await ask();
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ destination_id: "da-lat", question: "Ga Đà Lạt hoàn thành năm nào?", language: "auto", agent_session_id: "session-1" }));
  expect(api.createSessionMessage).not.toHaveBeenCalled();
  expect(api.narrate).not.toHaveBeenCalled();
  fireEvent.press(screen.getByLabelText("Xem nguồn 1: Lịch sử"));
  expect(await screen.findByText("Nguồn cho câu trả lời")).toBeTruthy();
  expect(screen.queryByText(source.source_url)).toBeNull();
  fireEvent.press(await screen.findByLabelText("Mở nguồn 1: Lịch sử"));
  expect(open).toHaveBeenCalledWith(source.source_url);
  open.mockRestore();
});

it("shortens verified references in saved answers while keeping source details available", async () => {
  const api = apiFixture();
  api.listSessionMessages.mockResolvedValue({ items: [{ ...message, content: `Ga hoàn thành năm 1938. [${source.doc_id} §${source.section}]` }], has_more: false, next_cursor: null });
  show(api, { agentSessionId: session.agent_session_id });
  // `[doc §section]` becomes an inline `.cite` pill showing "1".
  expect(await screen.findByText("Ga hoàn thành năm 1938. 1")).toBeTruthy();
  expect(screen.queryByText(new RegExp(`${source.doc_id} §`))).toBeNull();
  fireEvent.press(screen.getByLabelText("Xem nguồn 1: Lịch sử"));
  expect(await screen.findByText(source.quote)).toBeTruthy();
  expect(screen.getByLabelText("Mở nguồn 1: Lịch sử")).toBeTruthy();
});

it("opens only the selected source and keeps its original number", async () => {
  const second = { ...source, chunk_id: "da-lat:chunk:2", section: "Kiến trúc", quote: "Chi tiết kiến trúc." };
  const api = apiFixture();
  api.listSessionMessages.mockResolvedValue({ items: [{ ...message, citations_json: [source, second] }], has_more: false, next_cursor: null });
  show(api, { agentSessionId: session.agent_session_id });
  fireEvent.press(await screen.findByLabelText("Xem nguồn 2: Kiến trúc"));
  expect(await screen.findByText(second.quote)).toBeTruthy();
  expect(screen.queryByText(source.quote)).toBeNull();
  expect(screen.getByLabelText("Mở nguồn 2: Kiến trúc")).toBeTruthy();
  fireEvent.press(screen.getByLabelText("Đóng nguồn"));
  fireEvent.press(screen.getByLabelText("Xem nguồn 1: Lịch sử"));
  expect(await screen.findByText(source.quote)).toBeTruthy();
  expect(screen.queryByText(second.quote)).toBeNull();
  expect(screen.getByLabelText("Mở nguồn 1: Lịch sử")).toBeTruthy();
});

it("maps references to their source numbers and preserves unmatched text", () => {
  const other = { ...source, chunk_id: "da-lat:chunk:2", section: "Kiến trúc" };
  const sameSection = { ...source, chunk_id: "da-lat:chunk:3" };
  expect(formatNarrationCitations(`[${source.doc_id} §Lịch sử] [${source.doc_id} §Kiến trúc] [unknown §Khác]`, [source, other, sameSection]))
    .toBe("[1, 3] [2] [unknown §Khác]");
});

it("clears the composer immediately while the answer is pending", async () => {
  const api = apiFixture();
  let finishRun!: (value: NarrationRunResponse) => void;
  api.startNarrationRun.mockReturnValueOnce(new Promise((resolve) => { finishRun = resolve; }));
  show(api);
  await ask();
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalled());
  expect(screen.getByLabelText("Câu hỏi về địa điểm").props.value).toBe("");
  expect(screen.getByText("Ga Đà Lạt hoàn thành năm nào?")).toBeTruthy();
  await act(async () => { finishRun(run()); });
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
});

it("restores the question if creating the session fails", async () => {
  const api = apiFixture();
  api.createAgentSession.mockRejectedValueOnce(new Error("offline"));
  show(api);
  await ask();
  await waitFor(() => expect(screen.getByLabelText("Câu hỏi về địa điểm").props.value).toBe("Ga Đà Lạt hoàn thành năm nào?"));
  fireEvent.press(screen.getByText("Thử lại câu hỏi"));
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
});

it("keeps catalog and advanced settings out of the initial chat", async () => {
  show();
  await screen.findByText("Bạn muốn khám phá điều gì?");
  expect(screen.queryByLabelText("Tìm POI để hỏi")).toBeNull();
  expect(screen.queryByText("English")).toBeNull();
  expect(screen.getByLabelText("Câu hỏi về địa điểm")).toBeTruthy();
});

it("shows a memory suggestion only in legacy general chat, never in place Q&A", async () => {
  const api = apiFixture();
  const proposal = memoryProposal();
  api.startNarrationRun.mockResolvedValue({
    ...run({ ...answer, answer: null, citations: [] }),
    memory_suggestion: memorySuggestion(proposal)
  });
  const confirmMemoryProposal = jest.fn().mockResolvedValue({});
  show(api, { destinationId: "da-lat", chatIntent: "auto" }, jest.fn(), { confirmMemoryProposal } as never);

  await ask(proposal.source);

  expect(await screen.findByText("Lưu sở thích cho chuyến sau?")).toBeTruthy();
  expect(screen.getByText(`“${proposal.source}”`)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Chỉ dùng cho chuyến này" })).toBeNull();
  expect(screen.queryByText("Sở thích của bạn đã được lưu.")).toBeNull();
  fireEvent.press(screen.getByRole("button", { name: "Đồng ý lưu" }));
  fireEvent.press(await screen.findByRole("button", { name: "Tiếp tục" }));
  expect(await screen.findByText("Sở thích của bạn đã được lưu.")).toBeTruthy();
});

it("never shows a memory card on an out_of_scope place Q&A reply even if a response includes memory_suggestion", async () => {
  const api = apiFixture();
  const proposal = memoryProposal();
  const scopeNotice = "Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.";
  const scopeResult: NarrationResponse = {
    ...answer,
    run_id: "run-scope-mem",
    status: "completed",
    outcome: "out_of_scope",
    answer: scopeNotice,
    citations: [],
    poi_ids: []
  };
  api.startNarrationRun.mockResolvedValue({
    ...run(scopeResult),
    memory_suggestion: memorySuggestion(proposal)
  });
  api.listSessionMessages.mockResolvedValue({
    items: [
      { ...message, message_id: "u-mem", role: "user", content: proposal.source, citations_json: [], metadata_json: { outcome: "out_of_scope" }, run_id: "run-scope-mem" },
      { ...message, message_id: "a-mem", role: "assistant", content: scopeNotice, citations_json: [], metadata_json: { outcome: "out_of_scope" }, run_id: "run-scope-mem" }
    ],
    has_more: false,
    next_cursor: null
  });
  show(api, { destinationId: "da-lat", chatIntent: "knowledge" }, jest.fn(), { confirmMemoryProposal: jest.fn() } as never);

  await ask(proposal.source);

  expect(await screen.findByText(scopeNotice)).toBeTruthy();
  expect(screen.getByTestId("place-qa-scope-notice")).toBeTruthy();
  expect(screen.queryByText("Lưu sở thích cho chuyến sau?")).toBeNull();
  expect(screen.queryByText(/Chưa đủ bằng chứng/)).toBeNull();
});

it("trip-linked place QA has no trip scope or itinerary transfer and submits knowledge only", async () => {
  const api = apiFixture();
  api.getAgentSession.mockResolvedValue({ ...session, trip_id: "trip-1" });
  show(api, { destinationId: "da-lat", tripId: "trip-1", agentSessionId: "session-1" });
  await scope();
  expect(screen.queryByText("Chuyến đi của tôi")).toBeNull();
  fireEvent.press(await screen.findByText("Toàn điểm đến"));
  await ask();
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ intent: "knowledge" })));
  expect(screen.queryByText("Mở lịch trình để kiểm tra")).toBeNull();
});

it("allows manual POI selection and quick introduction without location", async () => {
  const api = show(); await scope();
  fireEvent.press(await screen.findByText("Ga Đà Lạt"));
  fireEvent.press(await screen.findByText("Giới thiệu nhanh"));
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ poi_ids: [poi.poi_id], question: "Giới thiệu Ga Đà Lạt" })));
  expect(nearbyPois).not.toHaveBeenCalled();
});

it("opens dedicated location consent sheet without mixing manual POI list, and switches to manual on refusal", async () => {
  show();
  fireEvent.press(await screen.findByText("Tôi đang ở đây"));
  expect(await screen.findByText("Xác định nơi bạn đang đứng")).toBeTruthy();
  expect(screen.queryByLabelText("Tìm POI để hỏi")).toBeNull();
  expect(screen.queryByText("Ga Đà Lạt")).toBeNull();
  expect(nearbyPois).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Không, chọn thủ công"));
  expect(nearbyPois).not.toHaveBeenCalled();
  expect(await screen.findByLabelText("Tìm POI để hỏi")).toBeTruthy();
  expect(screen.getByText("Ga Đà Lạt")).toBeTruthy();
});

it("shows nearby POIs with distance after consent and allows confirming one", async () => {
  jest.mocked(nearbyPois).mockResolvedValue([{ poi_id: poi.poi_id, distance_meters: 120 }]);
  show();
  fireEvent.press(await screen.findByText("Tôi đang ở đây"));
  fireEvent.press(await screen.findByText("Đồng ý dùng vị trí"));
  expect(await screen.findByText("Bạn đang ở đây phải không?")).toBeTruthy();
  expect(screen.getByText("~120 m")).toBeTruthy();
  expect(screen.queryByLabelText("Tìm POI để hỏi")).toBeNull();
  fireEvent.press(screen.getByLabelText("Có phải Ga Đà Lạt?"));
  expect(await screen.findByText("Bạn muốn biết gì về Ga Đà Lạt?")).toBeTruthy();
});

it("shows a soft notice when user appears far from the selected destination", async () => {
  jest.mocked(nearbyPois).mockResolvedValue([{ poi_id: poi.poi_id, distance_meters: 120_000 }]);
  show();
  fireEvent.press(await screen.findByText("Tôi đang ở đây"));
  fireEvent.press(await screen.findByText("Đồng ý dùng vị trí"));
  expect(await screen.findByText(/Có vẻ bạn đang ở xa Đà Lạt/)).toBeTruthy();
  expect(screen.getByLabelText("Có phải Ga Đà Lạt?")).toBeTruthy();
});

it("requests location only after consent and falls back to manual choice after denial", async () => {
  jest.mocked(nearbyPois).mockRejectedValue(new Error("denied"));
  const api = show(); await scope();
  fireEvent.press(await screen.findByText("Gợi ý địa điểm gần tôi"));
  expect(nearbyPois).not.toHaveBeenCalled();
  fireEvent.press(await screen.findByText("Đồng ý dùng vị trí"));
  expect(await screen.findByText(/Không lấy được vị trí/)).toBeTruthy();
  fireEvent.press(screen.getByText("Ga Đà Lạt"));
  await ask();
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledTimes(1));
  expect(api.startNarrationRun.mock.calls[0][0]).not.toHaveProperty("latitude");
});

it("can refuse location before the OS prompt", async () => {
  show(); await scope();
  fireEvent.press(await screen.findByText("Gợi ý địa điểm gần tôi"));
  fireEvent.press(await screen.findByText("Không, chọn thủ công"));
  expect(nearbyPois).not.toHaveBeenCalled();
  expect(screen.getByLabelText("Tìm POI để hỏi")).toBeTruthy();
});

it("allows overriding automatic language and length", async () => {
  const api = show();
  fireEvent.press(await screen.findByLabelText("Tùy chọn"));
  fireEvent.press(screen.getByText("English")); fireEvent.press(screen.getByText("Chi tiết")); fireEvent.press(screen.getByLabelText("Đóng"));
  await ask("When was Ga Đà Lạt completed?");
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ language: "en", mode: "detailed" })));
});

it("renders actual server stage and resumes polling after network loss without a second POST", async () => {
  const api = apiFixture();
  api.startNarrationRun.mockResolvedValue({ ...run(), status: "running", result: null, current_stage: "checking_citation" });
  api.getNarrationRun.mockRejectedValueOnce(new ApiClientError("unavailable", "offline")).mockResolvedValue(run());
  show(api); await ask();
  expect(await screen.findByText("Đang kiểm tra nguồn…")).toBeTruthy();
  const resume = await screen.findByText("Kiểm tra lượt đang xử lý");
  expect(screen.getByLabelText("Câu hỏi về địa điểm").props.editable).toBe(false);
  fireEvent.press(resume);
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
  expect(api.getNarrationRun).toHaveBeenCalledTimes(2);
});

it.each(["provider_unavailable", "generation_failed"] as const)("keeps technical %s separate from insufficient evidence", async (status) => {
  const api = apiFixture();
  api.startNarrationRun.mockResolvedValueOnce(run({ ...answer, status, answer: null, citations: [], retryable: true }));
  show(api); await ask();
  expect(await screen.findByText(status === "generation_failed" ? /Chưa tạo được câu trả lời hợp lệ/ : /Dịch vụ trả lời tạm thời gián đoạn/)).toBeTruthy();
  expect(screen.queryByText(answer.answer!)).toBeNull();
  expect(screen.getByLabelText("Câu hỏi về địa điểm").props.value).toContain("Ga Đà Lạt");
  fireEvent.press(screen.getByText("Thử lại câu hỏi"));
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(api.createAgentSession).toHaveBeenCalledTimes(1);
});

it("shows no-answer without fabricating a source", async () => {
  const api = apiFixture();
  api.startNarrationRun.mockResolvedValue(run({ ...answer, status: "insufficient_evidence", insufficient_evidence: true, answer: "Chưa đủ bằng chứng.", citations: [] }));
  api.listSessionMessages.mockResolvedValue({ items: [{ ...message, content: "Chưa đủ bằng chứng.", citations_json: [] }], has_more: false });
  show(api); await ask("Một chi tiết không có trong kho?");
  expect(await screen.findByText("Chưa đủ bằng chứng.")).toBeTruthy();
  expect(screen.queryByLabelText("Xem nguồn 1: Lịch sử")).toBeNull();
});

it("restores server POI context and continues in the same session", async () => {
  const api = apiFixture();
  api.listSessionMessages.mockResolvedValue({ items: [{ ...message, role: "user", metadata_json: { poi_ids: [poi.poi_id] } }], has_more: false });
  show(api, { agentSessionId: session.agent_session_id });
  await waitFor(() => expect(screen.getByLabelText(/Đổi ngữ cảnh: Ga Đà Lạt/)).toBeTruthy());
  await ask("Kiến trúc của nó có gì đặc biệt?");
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ agent_session_id: session.agent_session_id, poi_ids: [poi.poi_id] })));
  expect(api.createAgentSession).not.toHaveBeenCalled();
});

it("requires a new conversation confirmation when changing destination", async () => {
  const next = jest.fn();
  show(apiFixture(), { agentSessionId: session.agent_session_id }, next);
  await screen.findByText(answer.answer!); await scope();
  fireEvent.press(screen.getByText("Nha Trang"));
  expect(next).not.toHaveBeenCalled();
  fireEvent.press(await screen.findByText("Mở hội thoại mới"));
  expect(next).toHaveBeenCalledWith("nha-trang");
});

it("retries initialization instead of sending a draft when saved history fails", async () => {
  const api = apiFixture();
  api.listSessionMessages.mockRejectedValueOnce(new Error("offline"));
  show(api, { agentSessionId: session.agent_session_id, initialQuestion: "Lịch sử địa điểm?" });
  const retry = await screen.findByText("Thử kết nối lại");
  expect(screen.getByTestId("voice-input-button").props.accessibilityState.disabled).toBe(true);
  expect(screen.getByTestId("narration-send").props.accessibilityState.disabled).toBe(true);
  fireEvent.press(retry);
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(api.startNarrationRun).not.toHaveBeenCalled();
  expect(api.listSessionMessages).toHaveBeenCalledTimes(2);
  expect(screen.getByTestId("voice-input-button").props.accessibilityState.disabled).toBe(false);
  expect(screen.getByLabelText("Câu hỏi về địa điểm").props.value).toBe("Lịch sử địa điểm?");
});

it("keeps an unsent trip narration bound to its destination with knowledge-only scope", async () => {
  const next = jest.fn();
  show(apiFixture(), { tripId: "trip-1", destinationId: "da-lat" }, next);
  await screen.findByText("Bạn muốn khám phá điều gì?");
  expect(screen.getByText("Hỏi đáp địa điểm")).toBeTruthy();
  expect(screen.getByText("Đà Lạt")).toBeTruthy();
  await scope();
  expect(screen.queryByText("Chuyến đi của tôi")).toBeNull();
  fireEvent.press(screen.getByText("Toàn điểm đến"));
  expect(screen.getByLabelText(/Đổi ngữ cảnh: Khám phá/)).toBeTruthy();
  await scope();
  fireEvent.press(screen.getByText("Nha Trang"));
  fireEvent.press(await screen.findByText("Mở hội thoại mới"));
  expect(next).toHaveBeenCalledWith("nha-trang");
});

it("presents server clarification before another retrieval", async () => {
  const api = apiFixture();
  api.startNarrationRun.mockResolvedValueOnce(run({ ...answer, status: "needs_clarification", answer: "Bạn muốn hỏi địa điểm nào?", citations: [], clarification_options: [{ poi_id: poi.poi_id, title: "Ga Đà Lạt" }] }));
  show(api); await ask("Nó hoàn thành năm nào?");
  expect(await screen.findByText("Bạn muốn hỏi địa điểm nào?")).toBeTruthy();
  fireEvent.press(screen.getByText("Ga Đà Lạt"));
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledTimes(2));
  expect(api.startNarrationRun.mock.calls[1][0]).toEqual(expect.objectContaining({ poi_ids: [poi.poi_id], intent: "knowledge" }));
});

it("does not generate for an archived session", async () => {
  const api = apiFixture(); api.getAgentSession.mockResolvedValue({ ...session, status: "archived" });
  show(api, { agentSessionId: session.agent_session_id });
  expect(await screen.findByText(/Hội thoại đã lưu trữ/)).toBeTruthy();
  expect(screen.queryByTestId("narration-send")).toBeNull();
  expect(api.startNarrationRun).not.toHaveBeenCalled();
});

it("keeps history refresh separate from re-generation after a saved answer", async () => {
  const api = apiFixture(); api.listSessionMessages.mockRejectedValueOnce(new Error("offline"));
  show(api); await ask();
  expect(await screen.findByText(/Không cần gửi lại câu hỏi đã trả lời/)).toBeTruthy();
  expect(screen.getByLabelText("Xem nguồn 1: Lịch sử")).toBeTruthy();
  fireEvent.press(screen.getByText("Tải lại lịch sử"));
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
});

it("publishes one stable source component after history synchronization", async () => {
  const api = apiFixture();
  let finishHistory!: (value: { items: Message[]; has_more: boolean }) => void;
  api.listSessionMessages.mockReturnValueOnce(new Promise((resolve) => { finishHistory = resolve; }));
  show(api); await ask();
  await waitFor(() => expect(api.listSessionMessages).toHaveBeenCalled());
  expect(screen.queryByLabelText("Xem nguồn 1: Lịch sử")).toBeNull();
  await act(async () => { finishHistory({ items: [message], has_more: false }); });
  fireEvent.press(await screen.findByLabelText("Xem nguồn 1: Lịch sử"));
  expect(await screen.findByText("Nguồn cho câu trả lời")).toBeTruthy();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
});

it("blocks non-HTTP links and drops legacy trip evidence", () => {
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  render(<NarrationSources citations={narrationCitations([{ ...source, source_url: "javascript:alert(1)" }, { ...source, source_type: "trip_context", source_url: null }])} />);
  fireEvent.press(screen.getByLabelText("Mở nguồn 1: Lịch sử"));
  expect(open).not.toHaveBeenCalled();
  expect(screen.queryByText(/Thông tin từ lịch trình đã lưu/)).toBeNull();
  expect(screen.queryByLabelText("Mở nguồn 2: Lịch sử")).toBeNull();
  open.mockRestore();
});

it("avoids keyboard with padding and top inset offset on both android and ios", async () => {
  let listeners: Record<string, () => void> = {};
  const addListenerSpy = jest.spyOn(Keyboard, "addListener").mockImplementation((event, handler) => {
    listeners[event] = handler as () => void;
    return { remove: jest.fn() } as never;
  });
  try {
    for (const os of ["android", "ios"] as const) {
      listeners = {};
      const original = Platform.OS;
      Object.defineProperty(Platform, "OS", { configurable: true, get: () => os });
      try {
        const api = apiFixture();
        const view = render(
          <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 390, height: 844 }, insets: { top: 40, right: 0, bottom: 34, left: 0 } }}>
            <AuthProvider api={api as never}>
              <NarrationConversation options={{ destinationId: "da-lat" }} onBack={jest.fn()} />
            </AuthProvider>
          </SafeAreaProvider>
        );
        await view.findByTestId("narration-composer");
        const avoiding = view.UNSAFE_getByType(KeyboardAvoidingView);
        expect(avoiding.props.behavior).toBe("padding");
        expect(avoiding.props.keyboardVerticalOffset).toBe(40);
        expect(avoiding.findAllByProps({ testID: "narration-composer" }).length).toBeGreaterThan(0);

        const bottom = () => Object.assign({}, ...[view.getByTestId("narration-composer").props.style].flat(3)).paddingBottom;
        expect(bottom()).toBe(34);
        act(() => { (listeners.keyboardWillShow ?? listeners.keyboardDidShow)(); });
        expect(bottom()).toBe(8);
        act(() => { (listeners.keyboardWillHide ?? listeners.keyboardDidHide)(); });
        expect(bottom()).toBe(34);
        view.unmount();
      } finally {
        Object.defineProperty(Platform, "OS", { configurable: true, get: () => original });
      }
    }
  } finally {
    addListenerSpy.mockRestore();
  }
});

it("loads only delta messages via last_cursor, syncs older plan state, and renders in a FlatList", async () => {
  const olderPlanMessage: Message = {
    agent_session_id: "session-1",
    message_id: "msg-1",
    role: "assistant",
    content: "Đây là đề xuất kế hoạch của bạn.",
    citations_json: [],
    metadata_json: { request_intent: "auto" },
    created_at: "2026-11-22T00:00:00Z",
    plan_proposal: {
      proposal_id: "prop-1",
      status: "awaiting_approval",
      plan_count: 1,
      plans: [{
        plan_index: 1,
        destination_id: "da-lat",
        destination_name: "Đà Lạt",
        start_date: "2026-12-20",
        end_date: "2026-12-21",
        adults: 2,
        children_ages: [],
        child_heights_cm: [],
        budget_total_vnd: 5000000,
        budget_includes: [],
        defaulted_fields: [],
        interests: [],
        overridden_fields: [],
        preferred_poi_ids: [],
        pace: "moderate",
        transport: "driving-car"
      }]
    },
    created_plans: [{
      trip_id: "trip-old",
      destination_id: "da-lat",
      title: "Tên kế hoạch cũ",
      status: "draft",
      created_at: "2026-11-22T00:00:00Z",
      day_count: 2,
      stop_count: 3,
      is_deleted: false,
      preview_stops: []
    }]
  };
  const newerUserMessage: Message = {
    agent_session_id: "session-1",
    message_id: "msg-2",
    role: "user",
    content: "Ga Đà Lạt hoàn thành năm nào?",
    citations_json: [],
    metadata_json: {},
    created_at: "2026-11-22T00:01:00Z"
  };
  const newerAssistantMessage: Message = {
    ...message,
    message_id: "msg-3",
    created_at: "2026-11-22T00:01:05Z"
  };

  const getSessionPlanState = jest.fn().mockResolvedValue({
    proposals: [{
      message_id: "msg-1",
      plan_proposal: { ...olderPlanMessage.plan_proposal!, status: "approved" }
    }],
    created_plans: [{
      message_id: "msg-1",
      created_plans: [{ ...olderPlanMessage.created_plans![0], title: "Tên kế hoạch mới" }]
    }]
  });
  const api = {
    ...apiFixture(),
    listSessionMessages: jest
      .fn()
      .mockResolvedValueOnce({ items: [olderPlanMessage], has_more: false, next_cursor: null, last_cursor: "tail-cursor-1" })
      .mockResolvedValueOnce({ items: [newerUserMessage, newerAssistantMessage], has_more: false, next_cursor: null, last_cursor: "tail-cursor-2" }),
    getSessionPlanState
  };

  show(api, { destinationId: "da-lat", agentSessionId: "session-1", chatIntent: "auto" });

  expect(await screen.findByText("Tên kế hoạch cũ")).toBeTruthy();
  expect(screen.getByTestId("chat-plan-approve-prop-1")).toBeTruthy();
  expect(screen.UNSAFE_getByType(FlatList)).toBeTruthy();

  await ask();

  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(await screen.findByText("Tên kế hoạch mới")).toBeTruthy();
  expect(screen.queryByTestId("chat-plan-approve-prop-1")).toBeNull();
  expect(api.listSessionMessages).toHaveBeenNthCalledWith(1, "session-1", { limit: 100 });
  expect(api.listSessionMessages).toHaveBeenNthCalledWith(2, "session-1", { limit: 100, cursor: "tail-cursor-1" });
  expect(getSessionPlanState).toHaveBeenCalledWith("session-1");
});

it("keeps server order when consecutive messages differ by microseconds", async () => {
  const api = apiFixture();
  const first = { ...message, message_id: "first", role: "user", content: "Câu hỏi cũ", created_at: "2026-11-22T00:00:00.000001Z" };
  const question = { ...message, message_id: "z-question", role: "user", content: "Câu hỏi mới", created_at: "2026-11-22T00:00:01.123001Z" };
  const reply = { ...message, message_id: "a-reply", content: "Câu trả lời mới", created_at: "2026-11-22T00:00:01.123002Z" };
  api.listSessionMessages
    .mockResolvedValueOnce({ items: [first], has_more: false, next_cursor: null, last_cursor: "cursor-1" })
    .mockResolvedValueOnce({ items: [question, reply], has_more: false, next_cursor: null, last_cursor: "cursor-2" });
  api.startNarrationRun.mockResolvedValue(run({ ...answer, answer: reply.content }));
  show(api, { agentSessionId: session.agent_session_id });
  await screen.findByText(first.content);
  await ask(question.content);
  await screen.findByText(reply.content);
  await waitFor(() => expect(screen.UNSAFE_getByType(FlatList).props.data.map((item: Message) => item.message_id))
    .toEqual([first.message_id, question.message_id, reply.message_id]));
});

it("keeps the sent question visible until the persisted answer replaces it (no shrink-then-grow jump)", async () => {
  const api = apiFixture();
  let releaseHistory: (value: unknown) => void = () => undefined;
  api.listSessionMessages.mockReturnValue(new Promise((resolve) => { releaseHistory = resolve; }));
  show(api);
  await screen.findByText("Bạn muốn khám phá điều gì?");
  await ask();
  await waitFor(() => expect(api.listSessionMessages).toHaveBeenCalled());
  // The run finished but history is still loading: the question bubble must not disappear.
  expect(screen.getByText("Ga Đà Lạt hoàn thành năm nào?")).toBeTruthy();
  const userMessage: Message = { ...message, message_id: "message-0", role: "user", content: "Ga Đà Lạt hoàn thành năm nào?", citations_json: [], created_at: "2026-11-21T23:59:59Z" };
  await act(async () => { releaseHistory({ items: [userMessage, message], has_more: false, next_cursor: null }); });
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(screen.getAllByText("Ga Đà Lạt hoàn thành năm nào?")).toHaveLength(1);
});

it("shows a withheld private message as a locked note, not the raw server placeholder", async () => {
  const api = apiFixture();
  const placeholder = "[Thông tin riêng tư chỉ được giữ tạm để bạn chọn cách sử dụng.]";
  api.listSessionMessages.mockResolvedValue({ items: [{ ...message, message_id: "private-1", role: "user", content: placeholder, citations_json: [], created_at: "2026-11-21T23:00:00Z" }, message], has_more: false, next_cursor: null });
  show(api, { agentSessionId: session.agent_session_id });
  expect(await screen.findByText("Đã ẩn thông tin sức khỏe/cá nhân khỏi lịch sử trò chuyện")).toBeTruthy();
  expect(screen.queryByText(placeholder)).toBeNull();
});

it("handles Hello -> scope notice -> POI answer -> Thanks -> scope notice -> follow-up keeping topic, mixed greeting+question, and provider error", async () => {
  const scopeNotice = "Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.";
  const followUpAnswer = "Ga Đà Lạt nổi bật với ba mái chóp.";
  const transcript: Message[] = [];
  let seq = 0;

  const api = apiFixture();
  api.listSessionMessages.mockImplementation(async () => ({
    items: [...transcript],
    has_more: false,
    next_cursor: null
  }));
  api.startNarrationRun.mockImplementation(async (body) => {
    seq += 1;
    const runId = `run-flow-${seq}`;
    const stamp = `2026-12-15T00:0${seq}:00Z`;
    if (body.question === "Hello" || body.question === "Cảm ơn") {
      const result: NarrationResponse = {
        ...answer,
        run_id: runId,
        status: "completed",
        outcome: "out_of_scope",
        answer: scopeNotice,
        citations: [],
        poi_ids: []
      };
      transcript.push(
        { ...message, message_id: `u-${seq}`, role: "user", content: body.question, citations_json: [], metadata_json: { outcome: "out_of_scope", intent: "out_of_scope" }, run_id: runId, created_at: stamp },
        { ...message, message_id: `a-${seq}`, role: "assistant", content: scopeNotice, citations_json: [], metadata_json: { outcome: "out_of_scope", intent: "out_of_scope" }, run_id: runId, created_at: `2026-12-15T00:0${seq}:01Z` }
      );
      return { ...run(result), run_id: runId };
    }
    if (body.question === "Lỗi nhà cung cấp") {
      const result: NarrationResponse = {
        ...answer,
        run_id: runId,
        status: "provider_unavailable",
        outcome: null,
        answer: null,
        citations: [],
        insufficient_evidence: false,
        retryable: true,
        poi_ids: []
      };
      return { ...run(result), run_id: runId, status: "failed" };
    }
    const content = body.question.includes("Kiến trúc") ? followUpAnswer : answer.answer!;
    const result: NarrationResponse = {
      ...answer,
      run_id: runId,
      status: "completed",
      outcome: "knowledge",
      answer: content,
      citations: [source],
      poi_ids: [poi.poi_id]
    };
    transcript.push(
      { ...message, message_id: `u-${seq}`, role: "user", content: body.question, citations_json: [], metadata_json: { outcome: "knowledge", poi_ids: [poi.poi_id] }, run_id: runId, created_at: stamp },
      { ...message, message_id: `a-${seq}`, role: "assistant", content, citations_json: [source], metadata_json: { outcome: "knowledge", poi_ids: [poi.poi_id] }, run_id: runId, created_at: `2026-12-15T00:0${seq}:01Z` }
    );
    return { ...run(result), run_id: runId };
  });

  show(api, { destinationId: "da-lat", chatIntent: "knowledge" });
  await screen.findByText("Bạn muốn khám phá điều gì?");

  // 1. Hello -> scope notice (no citations, no false insufficient evidence, no memory card)
  await ask("Hello");
  expect(await screen.findByText(scopeNotice)).toBeTruthy();
  expect(screen.getAllByTestId("place-qa-scope-notice")).toHaveLength(1);
  expect(screen.queryByLabelText(/Xem nguồn/)).toBeNull();
  expect(screen.queryByText(/Chưa đủ bằng chứng/)).toBeNull();
  expect(screen.queryByText("Lưu sở thích cho chuyến sau?")).toBeNull();

  // 2. Mixed Hello + POI question -> grounded cited answer (no greeting echo)
  await ask("Hello, Ga Đà Lạt hoàn thành năm nào?");
  expect(await screen.findByText(answer.answer!)).toBeTruthy();
  expect(screen.getAllByLabelText("Xem nguồn 1: Lịch sử").length).toBeGreaterThanOrEqual(1);

  // 3. Cảm ơn -> scope notice, MUST preserve selected POI topic
  await waitFor(() => expect(screen.getByLabelText("Câu hỏi về địa điểm").props.editable).toBe(true));
  await ask("Cảm ơn");
  await waitFor(() => expect(api.startNarrationRun).toHaveBeenCalledTimes(3));
  await waitFor(() => expect(screen.getAllByTestId("place-qa-scope-notice")).toHaveLength(2));

  // 4. Follow-up after Cảm ơn still sends preserved poi_ids = [Ga Đà Lạt]
  await waitFor(() => expect(screen.getByLabelText("Câu hỏi về địa điểm").props.editable).toBe(true));
  await ask("Kiến trúc của nó có gì đặc biệt?");
  expect(await screen.findByText(followUpAnswer)).toBeTruthy();
  const followUpCall = api.startNarrationRun.mock.calls.at(-1)?.[0];
  expect(followUpCall.poi_ids).toEqual([poi.poi_id]);

  // 5. Provider error -> retryable error banner, never false insufficient-evidence badge
  await waitFor(() => expect(screen.getByLabelText("Câu hỏi về địa điểm").props.editable).toBe(true));
  await ask("Lỗi nhà cung cấp");
  expect(await screen.findByText(/Dịch vụ trả lời tạm thời gián đoạn/)).toBeTruthy();
  expect(screen.queryByText(/Chưa đủ bằng chứng/)).toBeNull();
});

it("accepts verified poi_catalog citations with attribution, keeps legacy citations, and rejects generic Backend labels or non-HTTP URLs", () => {
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  const catalogCitation = {
    chunk_id: "da-lat:fact:da-lat:poi:001:ticket_price:src:da-lat:poi:001:operator",
    doc_id: "da-lat:poi:001:ticket_price",
    section: "Thác Datanla · Giá vé",
    quote: "Thác Datanla: Giá vé tham khảo xác minh — Người lớn: 80.000 VND.",
    source_url: "https://dalattourist.com.vn/diem-den/khu-du-lich-datanla",
    source_type: "poi_catalog" as const,
    evidence_id: "da-lat:fact:da-lat:poi:001:ticket_price:src:da-lat:poi:001:operator",
    field: "ticket_price",
    source_id: "src:da-lat:poi:001:operator",
    source_label: "dalattourist.com.vn",
    verified_at: "2026-11-14"
  };
  const fakeBackendLabel = { ...catalogCitation, chunk_id: "fake-backend", source_label: "Backend" };
  const fakeScheme = { ...catalogCitation, chunk_id: "fake-scheme", section: "Liên kết không hợp lệ", source_url: "javascript:alert(1)" };
  const legacyTrip = { ...source, chunk_id: "trip", source_type: "trip_context" };

  const filtered = narrationCitations([source, catalogCitation, fakeBackendLabel, fakeScheme, legacyTrip]);
  expect(filtered.map((item) => item.chunk_id)).toEqual([source.chunk_id, catalogCitation.chunk_id, fakeScheme.chunk_id]);

  render(<NarrationSources citations={filtered} />);
  expect(screen.getByText("Thác Datanla · Giá vé")).toBeTruthy();
  expect(screen.getAllByText("Nguồn: dalattourist.com.vn · Xác minh 2026-11-14").length).toBeGreaterThanOrEqual(1);
  fireEvent.press(screen.getByLabelText("Mở nguồn 2: Thác Datanla · Giá vé"));
  expect(open).toHaveBeenCalledWith("https://dalattourist.com.vn/diem-den/khu-du-lich-datanla");
  fireEvent.press(screen.getByLabelText("Mở nguồn 3: Liên kết không hợp lệ"));
  expect(open).toHaveBeenCalledTimes(1);
  open.mockRestore();
});
