import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { ChatPlanJob } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { NarrationConversation } from "../src/features/guide/screens/NarrationChatScreen";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

const sessionId = "87db5652-dfb6-4be5-8a30-45663ac0ebab";
const proposalId = "e5541224-93e8-4e36-b4ec-f7bd01353f25";
const stamp = "2026-12-02T00:00:00Z";
const tripId = "40e7c239-6a92-4d66-9acb-6d1cbff0ed9a";
const summary = "Đà Lạt 20–22/12/2026, 2 người lớn, 5.000.000 ₫, chỗ ở tự động.";
const proposal = {
  proposal_id: proposalId,
  status: "awaiting_approval",
  plan_count: 1,
  plans: [{
    plan_index: 1, destination_id: "da-lat", destination_name: "Đà Lạt", adults: 2,
    start_date: "2026-12-20", end_date: "2026-12-22", budget_total_vnd: 5_000_000,
    lodging_mode: "auto", pace: "relaxed", defaulted_fields: ["pace"], overridden_fields: ["budget_total_vnd"]
  }]
};

function result(answer: string, details: Record<string, unknown> = {}) {
  return {
    run_id: tripId, destination_id: "da-lat", status: "completed", current_stage: "responding",
    progress: [{ stage: "responding" }],
    result: {
      run_id: tripId, destination_id: "da-lat", language: "vi", status: "completed", answer,
      citations: [], poi_ids: [], clarification_options: [], insufficient_evidence: false,
      retryable: false, progress: [{ stage: "responding" }], ...details
    }
  };
}

function mount(chatIntent: "auto" | "knowledge", memoryApi?: Record<string, jest.Mock>) {
  const session = {
    agent_session_id: sessionId, destination_id: "da-lat", trip_id: null, kind: "place_qa",
    title: "Hỏi đáp", status: "active", created_at: stamp, updated_at: stamp
  };
  const api = {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    createAgentSession: jest.fn().mockResolvedValue(session),
    getAgentSession: jest.fn().mockResolvedValue(session),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [], has_more: false, next_cursor: null }),
    startNarrationRun: jest.fn().mockResolvedValue(result(summary, { plan_proposal: proposal })),
    getNarrationRun: jest.fn(),
    getChatPlanJob: jest.fn().mockImplementation(() => new Promise(() => undefined))
  };
  const messages: Array<Record<string, unknown>> = [];
  api.listSessionMessages.mockImplementation(async () => ({ items: messages.slice(), has_more: false, next_cursor: null }));
  function respond(answer: string, fields: Record<string, unknown>) {
    api.startNarrationRun.mockImplementationOnce(async () => {
      const messageId = `message-${messages.length + 1}`;
      messages.push({
        message_id: messageId, agent_session_id: sessionId, role: "assistant", content: answer,
        created_at: stamp, citations_json: [], metadata_json: fields, ...fields
      });
      return result(answer, fields);
    });
  }
  const options = { destinationId: "da-lat" as const, chatIntent };
  render(<AuthProvider api={api as never} memoryApi={memoryApi as never}><NarrationConversation options={options} onBack={jest.fn()} onNew={jest.fn()} /></AuthProvider>);
  return { api, respond, messages };
}

async function send() {
  fireEvent.changeText(await screen.findByLabelText(/Câu hỏi|Tin nhắn/i), "Lập kế hoạch đi Đà Lạt");
  const sendButton = screen.getByTestId("narration-send");
  await waitFor(() => expect(sendButton.props.accessibilityState.disabled).toBe(false));
  await act(async () => { fireEvent.press(sendButton); });
}

it.each([
  ["synthetic-delivery", false], [null, false], ["synthetic-delivery", true],
] as const)("retries terminal history without duplicate cards (%s, manual: %s)", async (resultMessageId, manual) => {
  const { api, respond, messages } = mount("auto");
  const secondTripId = "9a1dd6cb-0371-452b-a99f-3fc88be2ddcb";
  const plans = [
    { plan_index: 1, destination_id: "da-lat", destination_name: "Da Lat", title: "Draft one" },
    { plan_index: 2, destination_id: "nha-trang", destination_name: "Nha Trang", title: "Draft two" }
  ];
  const running: ChatPlanJob = {
    job_id: "synthetic-job", agent_session_id: sessionId, proposal_id: proposalId, status: "running",
    plan_count: 2, completed_count: 0, failed_count: 0, created_at: stamp, updated_at: stamp,
    items: plans.map((plan) => ({ ...plan, status: "planning_itinerary" }))
  };
  const cards = [tripId, secondTripId].map((id, index) => ({
    ...plans[index], trip_id: id, status: "draft" as const, itinerary_confirmation: "draft" as const, created_at: stamp,
    budget_total_vnd: 5_000_000, is_deleted: false, preview_stops: []
  }));
  const completed: ChatPlanJob = {
    ...running, status: "completed", completed_count: 2, result_message_id: resultMessageId,
    created_plans: cards, summary_answer: "Created two drafts.",
    items: plans.map((plan, index) => ({ ...plan, status: "completed", card: cards[index] }))
  };
  respond(summary, { plan_proposal: proposal });
  respond("Background planning started", { plan_proposal: { ...proposal, status: "approved" }, plan_job: running });
  await send();
  await act(async () => { fireEvent.press(await screen.findByRole("button", { name: "Đồng ý tạo kế hoạch" })); });
  expect(await screen.findByText("Background planning started")).toBeVisible();
  expect(await screen.findByTestId("chat-plan-bg-progress")).toBeVisible();
  expect(screen.getByTestId("chat-plan-bg-cancel")).toBeVisible();

  api.getChatPlanJob.mockResolvedValue({ ...completed, status: "running", result_message_id: null });
  expect(await screen.findByText("Đang lưu kết quả")).toBeVisible();
  expect(screen.queryByTestId("chat-plan-bg-cancel")).toBeNull();

  const historyCalls = api.listSessionMessages.mock.calls.length;
  api.listSessionMessages.mockRejectedValueOnce(new Error("Synthetic history failure"));
  if (manual) {
    api.listSessionMessages.mockRejectedValueOnce(new Error("Synthetic history failure"))
      .mockRejectedValueOnce(new Error("Synthetic history failure"));
  }
  api.getChatPlanJob.mockResolvedValue(completed);
  const clarifyQuestion = "Ga mở cửa lúc mấy giờ?";
  const clarifyAnswer = "Bạn đang hỏi ga nào?";
  const clarifyOption = "Ga Đà Lạt";
  if (manual) {
    await screen.findByRole("button", { name: "Tải lại lịch sử" }, { timeout: 5000 });
    expect(api.listSessionMessages).toHaveBeenCalledTimes(historyCalls + 3);
    api.startNarrationRun.mockResolvedValueOnce(result(clarifyAnswer, {
      status: "needs_clarification", persisted: false,
      clarification_options: [{ poi_id: "da-lat:poi:002", title: clarifyOption }],
    }));
    fireEvent.changeText(screen.getByLabelText(/Câu hỏi|Tin nhắn/i), clarifyQuestion);
    await act(async () => { fireEvent.press(screen.getByTestId("narration-send")); });
    expect(await screen.findByText(clarifyAnswer)).toBeVisible();
  }
  messages.push({
    message_id: "synthetic-delivery", agent_session_id: sessionId, role: "assistant", content: "Created two drafts.",
    created_at: stamp, citations_json: [], created_plans: cards,
    metadata_json: { background_plan_delivery: true, plan_job_id: running.job_id }
  });
  if (manual) {
    const retry = screen.getByRole("button", { name: "Tải lại lịch sử" });
    expect(retry).toBeEnabled();
    await act(async () => { fireEvent.press(retry); });
    expect(screen.getByText(clarifyQuestion)).toBeVisible();
    expect(screen.getByText(clarifyAnswer)).toBeVisible();
    expect(screen.getByText(clarifyOption)).toBeVisible();
  }

  await screen.findByTestId(`chat-plan-card-${tripId}`, {}, { timeout: 5000 });
  expect(api.listSessionMessages).toHaveBeenCalledTimes(historyCalls + (manual ? 4 : 2));
  expect(screen.getAllByTestId(`chat-plan-card-${tripId}`)).toHaveLength(1);
  expect(screen.getAllByTestId(`chat-plan-card-${secondTripId}`)).toHaveLength(1);
  expect(screen.queryByTestId("chat-plan-bg-progress")).toBeNull();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(manual ? 3 : 2);
}, 10_000);

it.each([
  ["Đồng ý tạo kế hoạch", "approve", "approve_plan", "approved"],
  ["Huỷ", "cancel", "cancel_plan", "cancelled"]
])("sends the bound proposal action when pressing %s and prevents duplicates", async (label, control, action, status) => {
  const { api, respond } = mount("auto");
  respond(summary, { plan_proposal: proposal });
  const planJob = { job_id: "synthetic-job", agent_session_id: sessionId, proposal_id: proposalId,
    status: "running", plan_count: 1, completed_count: 0, failed_count: 0, created_at: stamp, updated_at: stamp,
    items: [{ plan_index: 1, destination_id: "da-lat", destination_name: "Đà Lạt", title: "Kế hoạch", status: "queued" }] };
  respond("Đã xử lý kế hoạch", { plan_proposal: { ...proposal, status }, ...(action === "approve_plan" ? { plan_job: planJob } : {}) });
  await send();
  expect(api.startNarrationRun).toHaveBeenNthCalledWith(1, expect.objectContaining({ intent: "auto" }));
  expect(await screen.findByText(summary)).toBeVisible();
  const button = await screen.findByRole("button", { name: label });
  expect(button).toHaveProp("testID", `chat-plan-${control}-${proposalId}`);
  await act(async () => { fireEvent.press(button); });
  await screen.findByText("Đã xử lý kế hoạch");
  if (action === "approve_plan") expect(await screen.findByTestId("chat-plan-bg-progress")).toBeVisible();
  expect(api.startNarrationRun).toHaveBeenNthCalledWith(2, expect.objectContaining({ action, proposal_id: proposalId, intent: "auto" }));
  for (const prefix of ["approve", "cancel"]) {
    const resolved = screen.queryByTestId(`chat-plan-${prefix}-${proposalId}`);
    if (resolved) {
      expect(resolved).toBeDisabled();
      fireEvent.press(resolved);
    }
  }
  expect(api.startNarrationRun).toHaveBeenCalledTimes(2);
});

it("locks place Q&A to knowledge and never renders proposal controls", async () => {
  const { api, respond } = mount("knowledge");
  respond("Câu trả lời về Đà Lạt", { plan_proposal: proposal });
  await send();
  await screen.findByText("Câu trả lời về Đà Lạt");
  expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ intent: "knowledge" }));
  expect(screen.queryByTestId(`chat-plan-approve-${proposalId}`)).toBeNull();
  expect(screen.queryByTestId(`chat-plan-cancel-${proposalId}`)).toBeNull();
});

it("shows draft, confirmed and deleted boards without chat rename or selection controls", async () => {
  const { respond } = mount("auto");
  const card = { trip_id: tripId, title: "Kế hoạch bên hồ", destination_id: "da-lat", created_at: stamp, budget_total_vnd: 5_000_000 };
  respond("Các kế hoạch của bạn", {
    created_plans: [
      { ...card, status: "draft", itinerary_confirmation: "draft" },
      { ...card, trip_id: sessionId, title: "Kế hoạch đã xác nhận", status: "planned", itinerary_confirmation: "confirmed" },
      { ...card, trip_id: proposalId, status: "draft", is_deleted: true }
    ]
  });
  await send();
  expect(await screen.findByText("Các kế hoạch của bạn")).toBeVisible();
  expect(await screen.findByTestId(`chat-plan-card-${tripId}`)).toHaveAccessibleName(/Mở kế hoạch/);
  expect(screen.getByTestId(`chat-plan-card-${sessionId}`)).toBeEnabled();
  expect(screen.getByText("Nháp")).toBeVisible();
  expect(screen.getByText("Đã lên lịch")).toBeVisible();
  expect(screen.getByText("Kế hoạch đã bị xoá")).toBeVisible();
  expect(screen.getByTestId(`chat-plan-card-${proposalId}`)).toBeDisabled();
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(screen.queryByRole("button", { name: /Đổi tên/ })).toBeNull();
});

it("keeps the completed board visible alongside a partial planning failure", async () => {
  const { respond } = mount("auto");
  const failure = "Đã tạo kế hoạch 1. Không thể tạo kế hoạch 2 vì dịch vụ tạm thời gián đoạn.";
  respond(failure, { created_plans: [{
    trip_id: tripId, title: "Kế hoạch 1", destination_id: "da-lat", status: "draft",
    itinerary_confirmation: "draft", created_at: stamp, budget_total_vnd: 5_000_000
  }] });
  await send();
  expect(await screen.findByText(failure)).toBeVisible();
  expect(await screen.findByTestId(`chat-plan-card-${tripId}`)).toBeEnabled();
  expect(screen.getAllByTestId(/^chat-plan-card-/)).toHaveLength(1);
});

const pacePreference = memoryProposal({
  proposal_id: "00000000-0000-4000-8000-000000000041", kind: "pace",
  value: { preferred_pace: "relaxed" }, source: "mình thích đi chậm"
});

it("shows the preference row inline on the proposal turn instead of the dialog", async () => {
  const memoryApi = { confirmMemoryProposal: jest.fn().mockResolvedValue({}), declineMemoryProposal: jest.fn() };
  const { api, messages } = mount("auto", memoryApi);
  const running = { ...result(summary), status: "running", current_stage: "proposing_plan", result: null, memory_suggestion: memorySuggestion(pacePreference) };
  api.startNarrationRun.mockResolvedValueOnce(running);
  api.getNarrationRun.mockImplementationOnce(async () => {
    messages.push({
      message_id: "message-proposal", agent_session_id: sessionId, role: "assistant", content: summary,
      created_at: stamp, citations_json: [], metadata_json: {}, plan_proposal: proposal
    });
    return { ...result(summary, { plan_proposal: proposal }), memory_suggestion: memorySuggestion(pacePreference) };
  });
  await send();
  const row = await screen.findByTestId("plan-memory-row", {}, { timeout: 3000 });
  expect(row).toBeVisible();
  expect(screen.queryByTestId("memory-suggestion-dialog")).toBeNull();
  expect(screen.getByRole("button", { name: "Đồng ý tạo kế hoạch" })).toBeEnabled();
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Lưu" })); });
  expect(memoryApi.confirmMemoryProposal).toHaveBeenCalledWith(pacePreference.proposal_id);
  expect(await screen.findByText("Đã lưu sở thích.")).toBeVisible();
});

it("keeps the dialog for suggestions on non-proposal turns", async () => {
  const { api } = mount("auto", { confirmMemoryProposal: jest.fn(), declineMemoryProposal: jest.fn() });
  api.startNarrationRun.mockResolvedValueOnce({
    ...result("Bạn muốn đi đâu?", { status: "needs_clarification", persisted: true, progress: [{ stage: "clarifying" }] }),
    memory_suggestion: memorySuggestion(memoryProposal({ sensitivity: "sensitive", requires_sensitive_consent: true }))
  });
  await send();
  expect(await screen.findByTestId("memory-suggestion-dialog")).toBeTruthy();
  expect(screen.queryByTestId("plan-memory-row")).toBeNull();
});
