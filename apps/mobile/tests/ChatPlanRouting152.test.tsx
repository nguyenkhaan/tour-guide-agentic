import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { AgentSession, NarrationResponse, NarrationRunResponse, TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { NarrationConversation, type NarrationOptions } from "../src/features/guide/screens/NarrationChatScreen";

const poiId = "da-lat:poi:002";
const proposalId = "plan-proposal-152";
const stamp = "2026-12-02T00:00:00Z";
const session: AgentSession = {
  agent_session_id: "chat-session-152", destination_id: "da-lat", trip_id: null,
  kind: "place_qa", legacy_general_chat: false, title: "General chat", status: "active", created_at: stamp, updated_at: stamp,
};
const citedAnswer: NarrationResponse = {
  run_id: "knowledge-turn", destination_id: "da-lat", language: "en", status: "completed",
  answer: "Da Lat Railway Station was completed in 1938.", insufficient_evidence: false,
  retryable: false, progress: [], clarification_options: [], poi_ids: [poiId],
  citations: [{ chunk_id: "da-lat:chunk:station", doc_id: "station-history", section: "History",
    quote: "The station was completed in 1938.", source_url: "https://example.org/history", source_type: "knowledge" }],
};
const proposedAnswer: NarrationResponse = {
  ...citedAnswer, run_id: "plan-turn", answer: "Here is your proposed weekend.", poi_ids: [], citations: [],
  plan_proposal: {
    proposal_id: proposalId, status: "awaiting_approval", plan_count: 1,
    plans: [{ plan_index: 1, destination_id: "da-lat", destination_name: "Da Lat",
      start_date: "2099-12-20", end_date: "2099-12-22", adults: 2, budget_total_vnd: 5_000_000,
      budget_includes: [], child_heights_cm: [], children_ages: [], defaulted_fields: [],
      interests: [], overridden_fields: [], preferred_poi_ids: [] }],
  },
};

function run(result: NarrationResponse): NarrationRunResponse {
  return { run_id: result.run_id, destination_id: "da-lat", status: "completed", progress: [], result };
}

function mount(options: NarrationOptions, requestIntents: ("auto" | "knowledge" | undefined)[] = []) {
  const api = {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Da Lat", name_en: "Da Lat" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [{ poi_id: poiId, name_vi: "Ga Đà Lạt" }] }),
    getAgentSession: jest.fn().mockResolvedValue(session),
    createAgentSession: jest.fn().mockResolvedValue(session),
    createTripAssistantSession: jest.fn().mockResolvedValue({ ...session, trip_id: options.tripId }),
    listAgentSessions: jest.fn().mockResolvedValue({ items: [] }),
    listSessionMessages: jest.fn().mockResolvedValue({ items: requestIntents.map((requestIntent, index) => ({
      message_id: `prior-question-${index}`, agent_session_id: session.agent_session_id, role: "user",
      content: "When was Da Lat Railway Station built?", created_at: stamp, citations_json: [],
      metadata_json: { intent: "knowledge", poi_ids: [poiId], ...(requestIntent ? { request_intent: requestIntent } : {}) },
    })) }),
    startNarrationRun: jest.fn().mockResolvedValue(run(proposedAnswer)),
  };
  render(<AuthProvider api={api as unknown as TourGuideApi}>
    <NarrationConversation options={{ destinationId: "da-lat", ...options }} />
  </AuthProvider>);
  return api;
}

async function send(question: string) {
  fireEvent.changeText(await screen.findByLabelText("Câu hỏi về địa điểm"), question);
  await waitFor(() => expect(screen.getByRole("button", { name: "Gửi" })).toBeEnabled());
  await act(async () => { fireEvent.press(screen.getByTestId("narration-send")); });
}

it.each([false, true])("preserves general-chat intent after place Q&A (reopened: %s)", async (resumed) => {
  const api = mount({ chatIntent: "auto", agentSessionId: resumed ? session.agent_session_id : undefined }, resumed ? ["auto", "knowledge"] : []);
  if (!resumed) {
    api.startNarrationRun.mockResolvedValueOnce(run(citedAnswer));
    await send("When was Da Lat Railway Station built?");
    expect(await screen.findByText(citedAnswer.answer!)).toBeVisible();
  }

  const followUp = "What is special about its architecture?";
  api.startNarrationRun.mockResolvedValueOnce(run({ ...citedAnswer, answer: "Architecture answer" }));
  await send(followUp);
  expect(await screen.findByText("Architecture answer")).toBeVisible();
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({
    agent_session_id: session.agent_session_id, question: followUp, poi_ids: [poiId], intent: "auto",
  }));

  const paraphrase = "Help me organize a weekend in Da Lat";
  await send(paraphrase);
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({
    agent_session_id: session.agent_session_id, question: paraphrase, poi_ids: [poiId], intent: "auto",
  }));
  expect(await screen.findByRole("button", { name: "Đồng ý tạo kế hoạch" })).toHaveProp("testID", `chat-plan-approve-${proposalId}`);
  expect(screen.getByRole("button", { name: "Huỷ" })).toHaveProp("testID", `chat-plan-cancel-${proposalId}`);
  await send("When does the station open?");
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ poi_ids: [], intent: "auto" }));
});

it.each([
  { history: "empty Guide session after an unsaved clarification", intents: [], poiIds: [] },
  { history: "legacy unmarked scoped history", intents: [undefined], poiIds: [poiId] },
  { history: "tagged knowledge history", intents: ["knowledge" as const], poiIds: [poiId] },
])("fails closed on reopen with $history", async ({ intents, poiIds }) => {
  const api = mount({ chatIntent: "auto", agentSessionId: session.agent_session_id }, intents);
  await send("Help me organize a weekend in Da Lat");
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({
    agent_session_id: session.agent_session_id, intent: "knowledge", poi_ids: poiIds,
  }));
  expect(api.createAgentSession).not.toHaveBeenCalled();
  expect(screen.queryByTestId(`chat-plan-approve-${proposalId}`)).toBeNull();
});

it.each([
  { label: "planning", scope: { progress: [{ stage: "clarifying" as const }] }, nextPoiIds: [], nextContext: "Khám phá · Da Lat" },
  { label: "unadorned narration", scope: {}, nextPoiIds: [poiId], nextContext: "Ga Đà Lạt · Da Lat" },
  { label: "narration destination", scope: { suggested_destination_id: "nha-trang" }, nextPoiIds: [poiId], nextContext: "Ga Đà Lạt · Da Lat" },
  { label: "narration POI", scope: { clarification_options: [{ poi_id: poiId, title: "Da Lat Station" }] }, nextPoiIds: [poiId], nextContext: "Ga Đà Lạt · Da Lat" },
])("keeps the right context pill and scope after a $label clarification", async ({ scope, nextPoiIds, nextContext }) => {
  const api = mount({ chatIntent: "auto", agentSessionId: session.agent_session_id }, ["auto"]);
  expect(await screen.findByRole("button", { name: "Đổi ngữ cảnh: Ga Đà Lạt · Da Lat" })).toBeVisible();
  const clarification: NarrationResponse = {
    ...citedAnswer, run_id: "clarification", status: "needs_clarification",
    answer: "Can you provide more details?", poi_ids: [], citations: [], suggested_destination_id: null, ...scope,
  };
  api.startNarrationRun.mockResolvedValueOnce(run(clarification));
  await send("Please organize a weekend");
  expect(await screen.findByText(clarification.answer!)).toBeVisible();
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ poi_ids: [poiId] }));
  expect(screen.getByRole("button", { name: `Đổi ngữ cảnh: ${nextContext}` })).toBeVisible();
  await send("Da Lat, please");
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ poi_ids: nextPoiIds, intent: "auto" }));
});

it.each<NarrationOptions>([
  {}, { poiId, chatIntent: "auto" }, { tripId: "linked-trip", chatIntent: "auto" },
])("keeps knowledge-only entrypoints locked: %j", async (options) => {
  const api = mount(options);
  await send("Help me organize a weekend in Da Lat");
  expect(await screen.findByText(proposedAnswer.answer!)).toBeVisible();
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ intent: "knowledge" }));
  expect(screen.queryByTestId(`chat-plan-approve-${proposalId}`)).toBeNull();
  expect(screen.queryByTestId(`chat-plan-cancel-${proposalId}`)).toBeNull();
});
