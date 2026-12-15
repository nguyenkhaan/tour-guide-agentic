import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { Keyboard, KeyboardAvoidingView, Platform } from "react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { CompanionRun, Message, TripCompanion } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { TripCompanionScreen } from "../src/features/trip_companion/screens/TripCompanionScreen";
import proposalFixture from "./fixtures/itineraryProposal.json";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

jest.mock("react-native-safe-area-context", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const mock = require("react-native-safe-area-context/jest/mock").default;
  return { ...mock, useSafeAreaInsets: () => ({ top: 0, right: 0, bottom: 34, left: 0 }) };
});

const NOW = "2026-11-27T00:00:00Z";

function msg(id: string, role: Message["role"], content: string, metadata: Record<string, unknown> = {}): Message {
  return { message_id: id, agent_session_id: "s1", role, content, citations_json: [], metadata_json: metadata, created_at: NOW } as Message;
}

function companionRun(status: CompanionRun["status"], extra: Partial<CompanionRun> = {}): CompanionRun {
  return {
    run_id: "r1",
    trip_id: "t1",
    destination_id: "da-lat",
    agent_session_id: "s1",
    status,
    steps: [{ stage: "queued", label: null, started_at: NOW }],
    user_message: msg("u1", "user", "Tiếp theo tôi đi đâu?"),
    assistant_message: status === "completed" ? msg("a1", "assistant", "Tiếp theo là Ga Đà Lạt.") : null,
    actions: [],
    ...extra
  } as CompanionRun;
}

const empty: TripCompanion = { session: null, messages: { items: [], has_more: false, next_cursor: null }, active_run: null } as TripCompanion;

function makeApi(overrides: Record<string, jest.Mock> = {}) {
  return {
    getTrip: jest.fn().mockResolvedValue({ trip_id: "t1", title: "Đà Lạt cuối tuần", start_date: null, end_date: null }),
    getTripCompanion: jest.fn().mockResolvedValue(empty),
    listCompanionMessages: jest.fn().mockResolvedValue({ items: [], has_more: false, next_cursor: null }),
    startCompanionRun: jest.fn().mockResolvedValue(companionRun("running")),
    getCompanionRun: jest.fn().mockResolvedValue(companionRun("completed")),
    cancelCompanionRun: jest.fn().mockResolvedValue(companionRun("cancelled")),
    ...overrides
  };
}

function show(api = makeApi()) {
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), canGoBack: () => true, addListener: jest.fn(() => jest.fn()) };
  render(
    <AuthProvider api={api as never}>
      <TripCompanionScreen navigation={navigation as never} route={{ key: "c", name: "TripCompanion", params: { tripId: "t1", destinationId: "da-lat" } } as never} />
    </AuthProvider>
  );
  return { api, navigation };
}

async function send(text: string) {
  fireEvent.changeText(await screen.findByLabelText("Hỏi trợ lý về chuyến đi"), text);
  fireEvent.press(screen.getByTestId("companion-send"));
}

beforeEach(() => jest.useFakeTimers());
afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
});

it("loads history and resumes active run on mount", async () => {
  const api = makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({
      ...empty,
      session: { agent_session_id: "s1", kind: "trip_companion", status: "active", created_at: NOW, updated_at: NOW },
      messages: { items: [msg("u0", "user", "Câu cũ")], has_more: false, next_cursor: null },
      active_run: companionRun("running")
    })
  });
  show(api);

  expect(await screen.findByText("Câu cũ")).toBeTruthy();
  expect(screen.getByTestId("companion-stop")).toBeTruthy();
  await act(async () => { jest.advanceTimersByTime(600); });

  expect(api.getCompanionRun).toHaveBeenCalledWith("t1", "r1");
  expect(api.startCompanionRun).not.toHaveBeenCalled();
  expect(await screen.findByText("Tiếp theo là Ga Đà Lạt.")).toBeTruthy();
});

it("sends a message and renders the answer after polling", async () => {
  const { api } = show();

  await send("Tiếp theo tôi đi đâu?");
  expect(await screen.findByText("Tiếp theo tôi đi đâu?")).toBeTruthy();
  expect(screen.getByTestId("thinking-steps")).toBeTruthy();
  await act(async () => { jest.advanceTimersByTime(600); });

  expect(api.startCompanionRun).toHaveBeenCalledWith("t1", expect.objectContaining({ content: "Tiếp theo tôi đi đâu?", language: "auto" }));
  expect(await screen.findByText("Tiếp theo là Ga Đà Lạt.")).toBeTruthy();
  expect(screen.queryByTestId("thinking-steps")).toBeNull();
  expect(screen.getByLabelText("Hỏi trợ lý về chuyến đi").props.value).toBe("");
});

it('stop shows "Đã dừng · Gửi lại" and resend posts again', async () => {
  const cancelled = companionRun("cancelled", { user_message: msg("u1", "user", "Tiếp theo tôi đi đâu?", { run_status: "cancelled" }) });
  const { api } = show(makeApi({
    getCompanionRun: jest.fn().mockResolvedValue(companionRun("running")),
    cancelCompanionRun: jest.fn().mockResolvedValue(cancelled)
  }));

  await send("Tiếp theo tôi đi đâu?");
  await screen.findByTestId("companion-stop");
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Dừng trả lời" })); });

  expect(await screen.findByText("Đã dừng")).toBeTruthy();
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Gửi lại" })); });
  expect(api.startCompanionRun).toHaveBeenCalledTimes(2);
  expect(api.startCompanionRun.mock.calls[1][1].content).toBe("Tiếp theo tôi đi đâu?");
});

it("stop race shows answer", async () => {
  show(makeApi({
    getCompanionRun: jest.fn().mockResolvedValue(companionRun("running")),
    cancelCompanionRun: jest.fn().mockResolvedValue(companionRun("completed"))
  }));

  await send("Tiếp theo tôi đi đâu?");
  await screen.findByTestId("companion-stop");
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Dừng trả lời" })); });

  expect(await screen.findByText("Tiếp theo là Ga Đà Lạt.")).toBeTruthy();
  expect(screen.queryByText("Đã dừng")).toBeNull();
});

it("empty state shows three suggestions that send on tap", async () => {
  const { api } = show();

  for (const label of ["Tiếp theo tôi đi đâu?", "Gợi ý điều chỉnh lịch trình hôm nay", "Gợi ý món ngon gần điểm tiếp theo"]) {
    expect(await screen.findByRole("button", { name: label })).toBeTruthy();
  }
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Tiếp theo tôi đi đâu?" })); });

  expect(api.startCompanionRun).toHaveBeenCalledWith("t1", expect.objectContaining({ content: "Tiếp theo tôi đi đâu?" }));
});

it("409 resumes active run", async () => {
  const getTripCompanion = jest
    .fn()
    .mockResolvedValueOnce(empty)
    .mockResolvedValueOnce({ ...empty, active_run: companionRun("running") });
  const { api } = show(makeApi({
    getTripCompanion,
    startCompanionRun: jest.fn().mockRejectedValue(new ApiClientError("conflict", "running", 409))
  }));

  await send("Câu mới");
  await waitFor(() => expect(getTripCompanion).toHaveBeenCalledTimes(2));
  await act(async () => { jest.advanceTimersByTime(600); });

  expect(api.getCompanionRun).toHaveBeenCalledWith("t1", "r1");
});

it("401 shows login", async () => {
  show(makeApi({ getTripCompanion: jest.fn().mockRejectedValue(new ApiClientError("unauthorized", "expired", 401)) }));

  expect(await screen.findByText("Phiên đăng nhập đã hết hạn.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Đăng nhập" })).toBeTruthy();
});

it("401 while sending offers login", async () => {
  show(makeApi({ startCompanionRun: jest.fn().mockRejectedValue(new ApiClientError("unauthorized", "expired", 401)) }));

  await send("Câu hỏi");

  expect(await screen.findByText("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Đăng nhập" })).toBeTruthy();
});

it("shows memory suggestion inline only after answer completes and never re-offers after decline", async () => {
  const proposal = memoryProposal({
    trip_id: "t1",
    value: { preference: "like", cuisine_or_dish: "ăn chay" }
  });
  const suggestion = memorySuggestion(proposal);
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  const api = makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({ ...empty, active_run: companionRun("running", { memory_suggestion: null }) }),
    getCompanionRun: jest.fn().mockResolvedValue(companionRun("completed", { memory_suggestion: suggestion }))
  });

  show(api);
  // While running, no memory suggestion or blocking dialog appears before the answer.
  await waitFor(() => expect(screen.getByText("Tiếp theo tôi đi đâu?")).toBeTruthy());
  expect(screen.queryByTestId("memory-suggestion-row")).toBeNull();
  expect(screen.queryByTestId("memory-suggestion-dialog")).toBeNull();

  // After answer completes, answer renders first and inline MemorySuggestionRow appears below it.
  await act(async () => { jest.advanceTimersByTime(600); });
  expect(screen.getByText("Tiếp theo là Ga Đà Lạt.")).toBeTruthy();
  expect(await screen.findByTestId("memory-suggestion-row")).toBeTruthy();
  expect(screen.getByText(/Tôi thấy bạn thích ăn chay/)).toBeTruthy();

  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Hủy lưu sở thích" })); });
  expect(await screen.findByText("Đã hủy lưu sở thích.")).toBeTruthy();
  expect(screen.queryByTestId("memory-suggestion-dialog")).toBeNull();
  const decisions = fetchSpy.mock.calls.flatMap(([input]) => input instanceof Request ? [input] : [])
    .filter((request) => new URL(request.url).pathname === `/api/memory/proposals/${proposal.proposal_id}`);
  expect(decisions.map((request) => request.method)).toEqual(["DELETE"]);
});

it("opens separate consent dialog for sensitive memory suggestion in trip companion", async () => {
  const sensitiveProposal = memoryProposal({
    trip_id: "t1",
    kind: "dietary_allergy",
    sensitivity: "sensitive",
    requires_sensitive_consent: true,
    retention_days: 30,
    value: { item: "peanut", label_vi: "đậu phộng", severity: "high", note: null }
  });
  const api = makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({ ...empty, active_run: companionRun("running", { memory_suggestion: null }) }),
    getCompanionRun: jest.fn().mockResolvedValue(companionRun("completed", { memory_suggestion: memorySuggestion(sensitiveProposal) }))
  });

  show(api);
  await act(async () => { jest.advanceTimersByTime(600); });
  expect(await screen.findByText("Tiếp theo là Ga Đà Lạt.")).toBeTruthy();
  expect(await screen.findByText(/Lưu tối đa 30 ngày · cần xác nhận riêng/)).toBeTruthy();

  fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));
  expect(await screen.findByTestId("memory-suggestion-dialog")).toBeTruthy();
});

it("only the newest unanswered turn offers resend", async () => {
  const older = { ...msg("u1", "user", "Câu đã dừng", { run_status: "cancelled" }), created_at: "2026-11-27T00:00:01Z" };
  const resent = { ...msg("u2", "user", "Câu đã dừng"), created_at: "2026-11-27T00:00:02Z" };
  const answer = { ...msg("a2", "assistant", "Đã trả lời"), created_at: "2026-11-27T00:00:03Z" };
  show(makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({ ...empty, messages: { items: [answer, resent, older], has_more: false, next_cursor: null } })
  }));

  expect(await screen.findByText("Đã dừng")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Gửi lại" })).toBeNull();
});

it("503 keeps the typed question", async () => {
  show(makeApi({ startCompanionRun: jest.fn().mockRejectedValue(new ApiClientError("unavailable", "busy", 503)) }));

  await send("Giữ câu này");

  expect(await screen.findByText("Trợ lý đang bận hoặc mất kết nối. Câu hỏi vẫn được giữ, bạn có thể gửi lại.")).toBeTruthy();
  expect(screen.getByLabelText("Hỏi trợ lý về chuyến đi").props.value).toBe("Giữ câu này");
});

it("keyboard avoiding view uses padding on android and ios", async () => {
  for (const os of ["android", "ios"] as const) {
    const original = Platform.OS;
    Object.defineProperty(Platform, "OS", { configurable: true, get: () => os });
    show();
    await screen.findByTestId("companion-composer");
    const avoiding = screen.UNSAFE_getByType(KeyboardAvoidingView);
    expect(avoiding.props.behavior).toBe("padding");
    expect(avoiding.props.keyboardVerticalOffset).toBe(0);
    expect(avoiding.findAllByProps({ testID: "companion-composer" }).length).toBeGreaterThan(0);
    Object.defineProperty(Platform, "OS", { configurable: true, get: () => original });
    screen.unmount();
  }
});

it("composer drops bottom inset while keyboard is shown", async () => {
  const listeners: Record<string, () => void> = {};
  jest.spyOn(Keyboard, "addListener").mockImplementation((event, handler) => {
    listeners[event] = handler as () => void;
    return { remove: jest.fn() } as never;
  });
  show();
  const composer = await screen.findByTestId("companion-composer");
  const bottom = () => Object.assign({}, ...[screen.getByTestId("companion-composer").props.style].flat(3)).paddingBottom;
  expect(bottom()).toBe(34);
  expect(composer).toBeTruthy();

  act(() => { (listeners.keyboardWillShow ?? listeners.keyboardDidShow)(); });
  expect(bottom()).toBe(8);
  act(() => { (listeners.keyboardWillHide ?? listeners.keyboardDidHide)(); });
  expect(bottom()).toBe(34);
});

it("action chips navigate with existing route params", async () => {
  const answer = msg("a1", "assistant", "Mở ngày 2 nhé.", { actions: [{ type: "open_itinerary_day", day_number: 2 }, { type: "open_place_qa", poi_id: "da-lat:poi:002" }] });
  const { navigation } = show(makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({ ...empty, messages: { items: [answer], has_more: false, next_cursor: null } })
  }));

  fireEvent.press(await screen.findByRole("button", { name: "Mở ngày 2" }));
  expect(screen.queryByRole("button", { name: "Hỏi về địa điểm này" })).toBeNull();

  expect(navigation.navigate).toHaveBeenCalledWith("ItineraryEdit", { tripId: "t1", dayNumber: 2, initialMode: "note" });
  expect(navigation.navigate).not.toHaveBeenCalledWith("NarrationChat", expect.anything());
});

it("an unanswered newest turn without an active run offers resend", async () => {
  const { api } = show(makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({
      ...empty,
      messages: { items: [msg("u9", "user", "Câu bị gián đoạn"), msg("a8", "assistant", "Câu trả lời cũ")], has_more: false, next_cursor: null }
    })
  }));

  expect(await screen.findByText("Chưa trả lời được")).toBeTruthy();
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Gửi lại" })); });

  expect(api.startCompanionRun).toHaveBeenCalledWith("t1", expect.objectContaining({ content: "Câu bị gián đoạn" }));
});

it("a second send while the first POST is in flight keeps the second question in the composer", async () => {
  let resolveStart!: (value: CompanionRun) => void;
  const api = makeApi({
    startCompanionRun: jest.fn().mockImplementation(() => new Promise<CompanionRun>((resolve) => { resolveStart = resolve; }))
  });
  show(api);

  await send("Câu 1");
  fireEvent.changeText(screen.getByLabelText("Hỏi trợ lý về chuyến đi"), "Câu 2");
  fireEvent.press(screen.getByTestId("companion-send"));

  expect(api.startCompanionRun).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText("Hỏi trợ lý về chuyến đi").props.value).toBe("Câu 2");
  await act(async () => resolveStart(companionRun("running")));
});

it("resending an old question keeps the draft being typed", async () => {
  const cancelled = companionRun("cancelled", { user_message: msg("u1", "user", "Tiếp theo tôi đi đâu?", { run_status: "cancelled" }) });
  show(makeApi({
    getCompanionRun: jest.fn().mockResolvedValue(companionRun("running")),
    cancelCompanionRun: jest.fn().mockResolvedValue(cancelled)
  }));

  await send("Tiếp theo tôi đi đâu?");
  await screen.findByTestId("companion-stop");
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Dừng trả lời" })); });
  await screen.findByText("Đã dừng");
  fireEvent.changeText(screen.getByLabelText("Hỏi trợ lý về chuyến đi"), "Câu đang gõ");
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Gửi lại" })); });

  expect(screen.getByLabelText("Hỏi trợ lý về chuyến đi").props.value).toBe("Câu đang gõ");
});

it("failing to load older messages shows a retry", async () => {
  const api = makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({
      ...empty,
      session: { agent_session_id: "s1", kind: "trip_companion", status: "active", created_at: NOW, updated_at: NOW },
      messages: { items: [msg("u0", "user", "Câu cũ")], has_more: true, next_cursor: "c1" }
    }),
    listCompanionMessages: jest.fn().mockRejectedValue(new ApiClientError("unavailable", "offline"))
  });
  show(api);

  await screen.findByText("Câu cũ");
  await act(async () => { fireEvent(screen.getByTestId("companion-transcript"), "onEndReached"); });

  expect(await screen.findByText("Không tải được tin nhắn cũ hơn.")).toBeTruthy();
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Thử lại" })); });
  expect(api.listCompanionMessages).toHaveBeenCalledTimes(2);
});


it("restores a pending itinerary edit from history and saves only on its button", async () => {
  const proposal = { ...proposalFixture, operation: "update", status: "awaiting_confirmation",
    base_version: 1, target_trip_id: "t1", expires_at: new Date(Date.now() + 60_000).toISOString() };
  const reply = { ...msg("proposal-message", "assistant", "Xem phần thay đổi bên dưới."), itinerary_proposal: proposal };
  const confirm = jest.fn().mockResolvedValue({ proposal: { ...proposal, status: "applied", result_trip_id: "t1" } });
  const api = makeApi({
    getTripCompanion: jest.fn().mockResolvedValue({ ...empty,
      messages: { items: [reply], has_more: false, next_cursor: null } }),
    getItineraryProposal: jest.fn().mockResolvedValue(proposal),
    confirmItineraryProposal: confirm
  });
  show(api);
  expect(await screen.findByTestId("itinerary-update-diff")).toBeTruthy();
  expect(confirm).not.toHaveBeenCalled();
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" })));
  expect(confirm).toHaveBeenCalledWith(proposal.session_id, proposal.proposal_id,
    expect.objectContaining({ revision: proposal.revision, digest: proposal.digest }));
  expect(api.startCompanionRun).not.toHaveBeenCalled();
});


it("restores input after the server loses a previously accepted run", async () => {
  const api = makeApi({ getCompanionRun: jest.fn().mockRejectedValue(new ApiClientError("unexpected", "Lost run", 404)) });
  show(api);
  await send("Chuẩn bị hành lý cho chuyến này");
  await waitFor(() => expect(api.startCompanionRun).toHaveBeenCalledTimes(1));
  await act(async () => { jest.advanceTimersByTime(600); });
  expect(screen.getByLabelText("Hỏi trợ lý về chuyến đi").props.value).toBe("Chuẩn bị hành lý cho chuyến này");
});
