import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { AgentSession, Message, NarrationResponse, NarrationRunResponse, TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { NarrationConversation } from "../src/features/guide/screens/NarrationChatScreen";

const poiId = "da-lat:poi:002";
const proposalId = "proposal-153";
const stamp = "2026-12-02T00:00:00Z";
const edit = "Please make four plans instead.";
const reply = "Please choose at most 3 plans.";
const session: AgentSession = {
  agent_session_id: "session-153", destination_id: "da-lat", trip_id: null,
  kind: "place_qa", title: "General chat", status: "active", created_at: stamp, updated_at: stamp,
};
const clarification: NarrationResponse = {
  run_id: "clarification-run", destination_id: "da-lat", language: "en", status: "needs_clarification",
  answer: reply, insufficient_evidence: false, retryable: false, progress: [{ stage: "clarifying" }],
  clarification_options: [], poi_ids: [], citations: [],
};

function priorHistory(status: NonNullable<Message["plan_proposal"]>["status"] = "awaiting_approval"): Message[] {
  return [
    { message_id: "prior-question", agent_session_id: session.agent_session_id, role: "user",
      content: "Plan a weekend in Da Lat.", created_at: stamp, metadata_json: { request_intent: "auto", poi_ids: [poiId] } },
    { message_id: "prior-proposal", agent_session_id: session.agent_session_id, role: "assistant",
      content: "Here is your proposed weekend.", created_at: stamp,
      plan_proposal: { proposal_id: proposalId, plan_count: 1, plans: [], status } },
  ];
}

function persistedHistory(status: NonNullable<Message["plan_proposal"]>["status"]): Message[] {
  return [...priorHistory(status),
    { message_id: "edit-question", agent_session_id: session.agent_session_id, role: "user", content: edit, created_at: stamp },
    { message_id: "edit-reply", agent_session_id: session.agent_session_id, role: "assistant", content: reply,
      created_at: stamp, run_id: clarification.run_id },
  ];
}

function run(result: NarrationResponse): NarrationRunResponse {
  return { run_id: result.run_id, destination_id: "da-lat", status: "completed", progress: [], result };
}

function mount(chatIntent: "auto" | "knowledge" = "auto", initialHistory: Message[] | null = priorHistory()) {
  const onNew = jest.fn();
  const api = {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Da Lat" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [{ poi_id: poiId, name_vi: "Ga Đà Lạt" }] }),
    getAgentSession: jest.fn().mockResolvedValue(session),
    createAgentSession: jest.fn().mockResolvedValue(session),
    listSessionMessages: jest.fn().mockResolvedValue({ items: initialHistory ?? [], has_more: false }),
    startNarrationRun: jest.fn().mockResolvedValue(run(clarification)),
  };
  render(<AuthProvider api={api as unknown as TourGuideApi}>
    <NarrationConversation options={{ agentSessionId: initialHistory ? session.agent_session_id : undefined, chatIntent }} onNew={onNew} />
  </AuthProvider>);
  return { api, onNew };
}

const approve = () => screen.getByTestId(`chat-plan-approve-${proposalId}`);
const cancel = () => screen.getByTestId(`chat-plan-cancel-${proposalId}`);
const composer = () => screen.getByLabelText("Câu hỏi về địa điểm");
const retryHistory = () => screen.getByRole("button", { name: "Tải lại lịch sử" });
const scopedContext = "Đổi ngữ cảnh: Ga Đà Lạt · Da Lat";
const overflowQuestion = "Add Xuan Huong Lake to plan 1.";
const overflowReply = "Plan 1 can have at most 20 preferred stops. Remove at least one stop and try again.";
const overflow = { ...clarification, answer: overflowReply, persisted: false };

async function send(text = edit) {
  fireEvent.changeText(await screen.findByLabelText("Câu hỏi về địa điểm"), text);
  await waitFor(() => expect(screen.getByTestId("narration-send")).toBeEnabled());
  await act(async () => { fireEvent.press(screen.getByTestId("narration-send")); });
}

function deferredHistory() {
  let resolve!: (page: Awaited<ReturnType<TourGuideApi["listSessionMessages"]>>) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<Awaited<ReturnType<TourGuideApi["listSessionMessages"]>>>((success, failure) => {
    resolve = success;
    reject = failure;
  });
  return { promise, resolve, reject };
}

it("keeps the active proposal actionable after a transient stop overflow", async () => {
  const { api } = mount();
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();
  api.startNarrationRun.mockResolvedValueOnce(run(overflow));

  await send(overflowQuestion);

  expect(await screen.findByText(overflowReply)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Tải lại lịch sử" })).toBeNull();
  expect(api.listSessionMessages).toHaveBeenCalledTimes(1);
  expect(approve()).toBeEnabled();
  expect(cancel()).toBeEnabled();

  api.startNarrationRun.mockResolvedValueOnce(run({ ...clarification, status: "completed", answer: "Approved." }));
  await act(async () => { fireEvent.press(approve()); });
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({
    action: "approve_plan", proposal_id: proposalId,
  }));
});

it("shows an initial transient stop overflow and clears the composer for the next turn", async () => {
  const { api } = mount("auto", null);
  api.startNarrationRun.mockResolvedValueOnce(run(overflow));

  await send("Plan a weekend in Da Lat with 21 preferred stops.");

  expect(await screen.findByText(overflowReply)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Tải lại lịch sử" })).toBeNull();
  expect(api.listSessionMessages).not.toHaveBeenCalled();
  expect(api.startNarrationRun).toHaveBeenCalledWith(expect.objectContaining({ intent: "auto" }));
  expect(composer()).toHaveDisplayValue("");
  fireEvent.changeText(composer(), "Remove one preferred stop.");
  expect(screen.getByTestId("narration-send")).toBeEnabled();
});

it.each(["superseded", "expired"] as const)("removes %s proposal controls after reconciling the persisted clarification", async (status) => {
  const { api } = mount();
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();
  api.listSessionMessages.mockResolvedValueOnce({ items: persistedHistory(status), has_more: false });

  await send();

  expect(api.listSessionMessages).toHaveBeenNthCalledWith(2, session.agent_session_id, { limit: 100 });
  expect(screen.queryByTestId(`chat-plan-approve-${proposalId}`)).toBeNull();
  expect(screen.queryByTestId(`chat-plan-cancel-${proposalId}`)).toBeNull();
  expect(screen.getAllByText(reply)).toHaveLength(1);
  expect(composer()).toHaveDisplayValue("");
  expect(screen.getByRole("button", { name: "Đổi ngữ cảnh: Khám phá · Da Lat" })).toBeVisible();
});

it("preserves actionable controls when authoritative history keeps the proposal active", async () => {
  const { api } = mount();
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();
  api.listSessionMessages.mockResolvedValueOnce({ items: persistedHistory("awaiting_approval"), has_more: false });

  await send();

  expect(api.listSessionMessages).toHaveBeenCalledTimes(2);
  expect(approve()).toBeEnabled();
  expect(cancel()).toBeEnabled();
  expect(screen.getAllByText(reply)).toHaveLength(1);
});

it.each(["failed", "stale"])("fails closed after a %s history reload and reconciles on authoritative retry", async (result) => {
  const { api } = mount();
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();
  if (result === "failed") api.listSessionMessages.mockRejectedValueOnce(new Error("History unavailable"));

  await send();

  expect(approve()).toBeDisabled();
  expect(cancel()).toBeDisabled();
  await act(async () => { fireEvent.press(approve()); fireEvent.press(cancel()); });
  expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
  expect(screen.getAllByText(reply)).toHaveLength(1);

  await act(async () => { fireEvent.press(retryHistory()); });
  expect(approve()).toBeDisabled();
  expect(screen.getAllByText(reply)).toHaveLength(1);

  api.listSessionMessages.mockResolvedValueOnce({ items: persistedHistory("awaiting_approval"), has_more: false });
  await act(async () => { fireEvent.press(retryHistory()); });

  expect(approve()).toBeEnabled();
  expect(cancel()).toBeEnabled();
  expect(screen.queryByRole("button", { name: "Tải lại lịch sử" })).toBeNull();
  expect(screen.getAllByText(reply)).toHaveLength(1);
});

it("does not start another history retry while a retry is in flight", async () => {
  const { api } = mount();
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();
  await send();
  const delayed = deferredHistory();
  api.listSessionMessages.mockReturnValueOnce(delayed.promise);

  fireEvent.press(retryHistory());
  expect(retryHistory()).toBeDisabled();
  fireEvent.press(retryHistory());
  expect(api.listSessionMessages).toHaveBeenCalledTimes(3);

  await act(async () => { delayed.resolve({ items: persistedHistory("superseded"), has_more: false }); });
  expect(screen.getAllByText(reply)).toHaveLength(1);
  expect(screen.queryByTestId(`chat-plan-approve-${proposalId}`)).toBeNull();
  expect(screen.queryByTestId(`chat-plan-cancel-${proposalId}`)).toBeNull();
});

it.each(["stale success", "failure"])("ignores a delayed retry %s after a follow-up has loaded authoritative history", async (outcome) => {
  const { api } = mount();
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();
  await send();
  const delayed = deferredHistory();
  api.listSessionMessages.mockReturnValueOnce(delayed.promise);
  fireEvent.press(retryHistory());

  const answer = "Your trip details are noted.";
  api.startNarrationRun.mockResolvedValueOnce(run({ ...clarification, status: "completed", run_id: "follow-up-run", answer, progress: [] }));
  api.listSessionMessages.mockResolvedValueOnce({ items: [...persistedHistory("superseded"), {
    message_id: "follow-up-reply", agent_session_id: session.agent_session_id, role: "assistant", content: answer,
    created_at: stamp, run_id: "follow-up-run",
  }], has_more: false });
  await send("What should I bring?");
  expect(screen.getAllByText(reply)).toHaveLength(1);

  await act(async () => {
    if (outcome === "stale success") delayed.resolve({ items: priorHistory(), has_more: false });
    else delayed.reject(new Error("Old retry failed"));
  });

  expect(screen.getAllByText(reply)).toHaveLength(1);
  expect(screen.getAllByText(answer)).toHaveLength(1);
  expect(screen.queryByTestId(`chat-plan-approve-${proposalId}`)).toBeNull();
  expect(screen.queryByTestId(`chat-plan-cancel-${proposalId}`)).toBeNull();
  expect(screen.queryByRole("button", { name: "Tải lại lịch sử" })).toBeNull();
});

it("does not treat an older clarification with identical text as the new persisted turn", async () => {
  const olderTurn: Message[] = [
    { message_id: "older-question", agent_session_id: session.agent_session_id, role: "user",
      content: "Can you make five plans?", created_at: stamp },
    { message_id: "older-reply", agent_session_id: session.agent_session_id, role: "assistant",
      content: reply, created_at: stamp, run_id: "older-clarification-run" },
  ];
  const { api } = mount("auto", [...olderTurn, ...priorHistory()]);
  expect(await screen.findByTestId(`chat-plan-approve-${proposalId}`)).toBeEnabled();

  await send();

  expect(api.listSessionMessages).toHaveBeenCalledTimes(2);
  expect(approve()).toBeDisabled();
  expect(cancel()).toBeDisabled();
});

it.each(["auto", "knowledge"] as const)("keeps local narration clarification and POI scope in %s chat", async (intent) => {
  const { api, onNew } = mount(intent);
  await screen.findByRole("button", { name: scopedContext });
  api.startNarrationRun.mockResolvedValueOnce(run({ ...clarification, progress: [],
    clarification_options: [{ poi_id: poiId, title: "Da Lat Station" }], suggested_destination_id: "nha-trang" }));

  await send("Which station should I visit?");

  expect(api.listSessionMessages).toHaveBeenCalledTimes(1);
  expect(composer()).toHaveDisplayValue("Which station should I visit?");
  expect(screen.getByRole("button", { name: scopedContext })).toBeVisible();
  if (intent === "auto") expect(approve()).toBeEnabled();
  expect(screen.getAllByText(reply)).toHaveLength(1);
  fireEvent.press(screen.getByRole("button", { name: "Mở hội thoại ở điểm đến đó" }));
  expect(onNew).toHaveBeenCalledWith("nha-trang", "Which station should I visit?");
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Da Lat Station" })); });
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ intent, poi_ids: [poiId] }));
});
