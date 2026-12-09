import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import type { ComponentProps } from "react";

import { ApiClientError } from "../src/api/client/errors";
import type { TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { NarrationChatScreen } from "../src/features/guide/screens/NarrationChatScreen";

const sessionId = "2cb95abd-60f0-43e8-b319-70b32473291f";
const proposalId = "30affff4-fcf2-4628-84b1-d3559201fe83";
const jobId = "393838d3-d1f2-44d4-a031-964c3a853cc0";
const tripId = "48ded440-2099-49be-b11f-33647e41b6c7";
const secondTripId = "5f0c39e2-9f26-4b33-a5e3-133f850431e2";
const stamp = "2026-12-02T00:00:00Z";
const firstPlan = "K\u1ebf ho\u1ea1ch b\u00ean h\u1ed3";
const secondPlan = "K\u1ebf ho\u1ea1ch ven bi\u1ec3n";
const acknowledgement = "\u0110\u00e3 b\u1eaft \u0111\u1ea7u t\u1ea1o k\u1ebf ho\u1ea1ch.";
const finalAnswer = "\u0110\u00e3 t\u1ea1o hai k\u1ebf ho\u1ea1ch nh\u00e1p.";
const concurrentAnswer = "Nh\u00e0 ga ho\u00e0n th\u00e0nh n\u0103m 1938.";
const progressId = "chat-plan-bg-progress";
const sendId = "narration-send";

const session = {
  agent_session_id: sessionId, destination_id: "da-lat", kind: "place_qa", title: "Synthetic chat",
  trip_id: null, status: "active", created_at: stamp, updated_at: stamp
};
const plans = [
  { plan_index: 1, destination_id: "da-lat", destination_name: "Da Lat", title: firstPlan },
  { plan_index: 2, destination_id: "nha-trang", destination_name: "Nha Trang", title: secondPlan }
] as const;
const proposal = {
  proposal_id: proposalId, plan_count: 2, status: "awaiting_approval",
  plans: plans.map((plan) => ({
    ...plan, start_date: "2026-12-20", end_date: "2026-12-20", adults: 2,
    budget_total_vnd: 5_000_000, lodging_mode: "none", budget_includes: [], child_heights_cm: [],
    children_ages: [], defaulted_fields: [], interests: [], overridden_fields: [], preferred_poi_ids: []
  }))
};
const firstCard = {
  trip_id: tripId, title: firstPlan, destination_id: "da-lat", status: "draft",
  itinerary_confirmation: "draft", created_at: stamp, budget_total_vnd: 5_000_000
};
const secondCard = { ...firstCard, trip_id: secondTripId, destination_id: "nha-trang", title: secondPlan };
const running = {
  job_id: jobId, agent_session_id: sessionId, proposal_id: proposalId, status: "running", plan_count: 2,
  completed_count: 0, failed_count: 0, created_plans: [], result_message_id: null, summary_answer: null,
  created_at: stamp, updated_at: stamp,
  items: [{ ...plans[0], status: "planning_itinerary" }, { ...plans[1], status: "queued" }]
};
const reviewing = { ...running, items: [{ ...plans[0], status: "reviewing_itinerary" }, running.items[1]] };
const partial = {
  ...running, completed_count: 1, created_plans: [firstCard],
  items: [{ ...plans[0], status: "completed", card: firstCard }, { ...plans[1], status: "reviewing_itinerary" }]
};
const completed = {
  ...partial, status: "completed", completed_count: 2, result_message_id: "synthetic-result",
  summary_answer: finalAnswer, created_plans: [firstCard, secondCard],
  items: [partial.items[0], { ...plans[1], status: "completed", card: secondCard }]
};
const cancelled = {
  ...running, status: "cancelled", items: plans.map((plan) => ({ ...plan, status: "cancelled" }))
};

function reply(runId: string, answer: string, fields: Record<string, unknown> = {}) {
  return {
    run_id: runId, destination_id: "da-lat", status: "completed", progress: [], ...fields,
    result: {
      run_id: runId, destination_id: "da-lat", status: "completed", language: "vi", answer, ...fields,
      insufficient_evidence: false, citations: [], retryable: false, progress: [], clarification_options: [], poi_ids: []
    }
  };
}

function message(messageId: string, content: string, fields: Record<string, unknown> = {}) {
  return {
    message_id: messageId, agent_session_id: sessionId, role: "assistant", content,
    created_at: stamp, citations_json: [], metadata_json: { request_intent: "auto", ...fields }, ...fields
  };
}

function setup(initialJobs: readonly unknown[] = []) {
  const history = [{ ...message("prior-turn", "Synthetic prior question"), role: "user" }];
  const api = {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Da Lat" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    getAgentSession: jest.fn().mockResolvedValue(session),
    listAgentSessions: jest.fn().mockResolvedValue({ items: [session] }),
    createAgentSession: jest.fn().mockResolvedValue(session),
    listSessionMessages: jest.fn().mockImplementation(async () => ({ items: [...history], has_more: false })),
    listSessionChatPlanJobs: jest.fn().mockResolvedValue({ items: initialJobs }),
    getChatPlanJob: jest.fn().mockResolvedValue(running),
    cancelChatPlanJob: jest.fn().mockResolvedValue(cancelled),
    startNarrationRun: jest.fn(),
    getNarrationRun: jest.fn()
  };
  const nav = {
    navigate: jest.fn(), push: jest.fn(), goBack: jest.fn(), getParent: jest.fn(), setOptions: jest.fn(),
    canGoBack: jest.fn().mockReturnValue(true), addListener: jest.fn().mockReturnValue(jest.fn()),
    isFocused: jest.fn().mockReturnValue(true)
  };
  function mount() {
    return render(<AuthProvider api={api as unknown as TourGuideApi}>
      <NarrationChatScreen
        route={{ key: "saved-chat", name: "NarrationChat", params: { agentSessionId: sessionId, destinationId: "da-lat", chatIntent: "auto" } }}
        navigation={nav as unknown as ComponentProps<typeof NarrationChatScreen>["navigation"]}
      />
    </AuthProvider>);
  }
  function respond(runId: string, answer: string, fields: Record<string, unknown> = {}) {
    api.startNarrationRun.mockImplementationOnce(async () => {
      history.push(message(runId, answer, fields));
      return reply(runId, answer, fields);
    });
  }
  return { api, history, mount, nav, respond };
}

async function send(text: string) {
  fireEvent.changeText(await screen.findByLabelText(/C\u00e2u h\u1ecfi|Tin nh\u1eafn/i), text);
  const button = screen.getByTestId(sendId);
  await waitFor(() => expect(button).toBeEnabled());
  await act(async () => { fireEvent.press(button); });
}

it("opens the composer on acknowledgement and renders another reply while the job is active", async () => {
  const { api, mount, respond } = setup();
  respond("proposal-run", "Synthetic travel proposal", { plan_proposal: proposal });
  respond("approval-run", acknowledgement, { plan_proposal: { ...proposal, status: "approved" }, plan_job: running });
  respond("question-run", concurrentAnswer);
  mount();
  await send("Synthetic trip request");
  await act(async () => { fireEvent.press(await screen.findByTestId(`chat-plan-approve-${proposalId}`)); });
  expect(await screen.findByText(acknowledgement)).toBeVisible();
  const banner = await screen.findByTestId(progressId);
  expect(banner).toHaveAccessibleName("Ti\u1ebfn tr\u00ecnh t\u1ea1o k\u1ebf ho\u1ea1ch n\u1ec1n");
  expect(screen.getByRole("status", { name: "Ti\u1ebfn tr\u00ecnh t\u1ea1o k\u1ebf ho\u1ea1ch n\u1ec1n" })).toHaveProp("testID", progressId);
  expect(screen.queryByText(/gather_facts|enrich_slots|planning_itinerary|\d+%/)).toBeNull();
  expect(screen.queryByRole("progressbar")).toBeNull();
  expect(screen.queryByRole("dialog")).toBeNull();
  await send("Synthetic concurrent question");
  expect(await screen.findByText(concurrentAnswer)).toBeVisible();
  expect(screen.getByTestId(progressId)).toBeVisible();
  expect(api.startNarrationRun).toHaveBeenCalledTimes(3);
  expect(api.startNarrationRun).toHaveBeenNthCalledWith(2, expect.objectContaining({ action: "approve_plan", proposal_id: proposalId }));
  expect(api.startNarrationRun).toHaveBeenNthCalledWith(3, expect.objectContaining({ question: "Synthetic concurrent question" }));
});

it("rehydrates on reopen, polls localized progress, and opens an individual ready plan", async () => {
  const { api, mount, nav } = setup([running]);
  const original = mount();
  expect(await screen.findByTestId(progressId)).toBeVisible();
  original.unmount();
  const before = api.listSessionChatPlanJobs.mock.calls.length;
  api.getChatPlanJob.mockResolvedValue(reviewing);
  mount();
  await waitFor(() => expect(api.listSessionChatPlanJobs.mock.calls.length).toBeGreaterThan(before));
  expect(api.listSessionChatPlanJobs.mock.lastCall?.[0]).toBe(sessionId);
  expect(await screen.findByText("\u0110ang ki\u1ec3m duy\u1ec7t", {}, { timeout: 5000 })).toBeVisible();
  api.getChatPlanJob.mockResolvedValue(partial);
  const open = await screen.findByTestId(`chat-plan-bg-open-${tripId}`, {}, { timeout: 5000 });
  expect(open).toHaveAccessibleName("M\u1edf k\u1ebf ho\u1ea1ch");
  expect(screen.getByTestId("chat-plan-bg-item-2")).toBeVisible();
  expect(screen.queryByTestId(`chat-plan-card-${tripId}`)).toBeNull();
  fireEvent.press(open);
  expect([...nav.navigate.mock.calls, ...nav.push.mock.calls]).toContainEqual([
    "ItineraryResult", expect.objectContaining({ tripId, returnToChat: true })
  ]);
}, 15_000);

it("replaces transient progress with one copy of each persisted plan card", async () => {
  const { api, history, mount } = setup([partial]);
  api.getChatPlanJob.mockResolvedValue(partial);
  mount();
  expect(await screen.findByTestId(`chat-plan-bg-open-${tripId}`)).toBeVisible();
  const before = api.listSessionMessages.mock.calls.length;
  history.push(message("synthetic-result", finalAnswer, {
    plan_job_id: jobId, background_plan_delivery: true, created_plans: completed.created_plans
  }));
  api.getChatPlanJob.mockResolvedValue(completed);
  await waitFor(() => {
    expect(Boolean(screen.queryByTestId(progressId))).toBe(false);
  }, { timeout: 5000 });
  expect(screen.getByText(finalAnswer)).toBeVisible();
  expect(api.listSessionMessages.mock.calls.length).toBeGreaterThan(before);
  expect(screen.queryByTestId(progressId)).toBeNull();
  expect(screen.queryByTestId(`chat-plan-bg-open-${tripId}`)).toBeNull();
  expect(screen.getAllByTestId(`chat-plan-card-${tripId}`)).toHaveLength(1);
  expect(screen.getAllByTestId(`chat-plan-card-${secondTripId}`)).toHaveLength(1);
}, 10_000);

it("sends one cancellation and disables Cancel only while the request is pending", async () => {
  const { api, mount } = setup([running]);
  let resolveCancel: (value: typeof cancelled) => void = () => undefined;
  api.cancelChatPlanJob.mockImplementation(() => new Promise((resolve) => { resolveCancel = resolve; }));
  mount();
  const cancel = await screen.findByTestId("chat-plan-bg-cancel");
  expect(cancel).toHaveAccessibleName("Hu\u1ef7 t\u1ea1o k\u1ebf ho\u1ea1ch");
  await act(async () => { fireEvent.press(cancel); });
  expect(cancel).toBeDisabled();
  fireEvent.press(cancel);
  expect(api.cancelChatPlanJob.mock.calls.map(([id]) => id)).toEqual([jobId]);
  await act(async () => { resolveCancel(cancelled); });
  await waitFor(() => expect(screen.queryByTestId("chat-plan-bg-cancel")).toBeNull());
});

it("stops polling after a 404 without retrying approval or blocking subsequent chat", async () => {
  jest.useFakeTimers();
  try {
    const { api, mount, respond } = setup([running]);
    api.getChatPlanJob.mockRejectedValue(new ApiClientError("unexpected", "Not found", 404));
    mount();
    expect(await screen.findByText(/gi\u00e1n \u0111o\u1ea1n|b\u1ecb ng\u1eaft|kh\u00f4ng c\u00f2n/i, {}, { timeout: 5000 })).toBeVisible();
    expect(api.getChatPlanJob.mock.lastCall?.[0]).toBe(jobId);
    const pollCount = api.getChatPlanJob.mock.calls.length;
    await act(async () => { await jest.advanceTimersByTimeAsync(10_000); });
    expect(api.getChatPlanJob).toHaveBeenCalledTimes(pollCount);
    expect(api.startNarrationRun).not.toHaveBeenCalled();
    respond("question-run", concurrentAnswer);
    await send("Synthetic question after interruption");
    expect(await screen.findByText(concurrentAnswer)).toBeVisible();
    expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
    expect(api.startNarrationRun).not.toHaveBeenCalledWith(expect.objectContaining({ action: "approve_plan" }));
  } finally {
    jest.useRealTimers();
  }
});
