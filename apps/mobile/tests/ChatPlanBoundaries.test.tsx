import { type ComponentProps, type ReactElement } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { GuideEntryDetail, NarrationRunResponse, TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AgentSessionsScreen } from "../src/features/conversation/screens/AgentSessionsScreen";
import { GuideDetailScreen } from "../src/features/guide/screens/GuideDetailScreen";
import { GuideListScreen } from "../src/features/guide/screens/GuideListScreen";
import { NarrationChatScreen, TripNarrationScreen } from "../src/features/guide/screens/NarrationChatScreen";
import { NarrationReaderScreen } from "../src/features/guide/screens/NarrationReaderScreen";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { emptyDraft, TripDraftProvider } from "../src/features/trip/TripDraftContext";

const proposalId = "test-plan-proposal";
const poiId = "da-lat:poi:001";
const stamp = "2026-12-02T00:00:00Z";
const session = {
  agent_session_id: "test-chat-session", destination_id: "da-lat", trip_id: null,
  kind: "place_qa", title: "Hội thoại đã lưu", status: "active", updated_at: stamp
};
const proposalRun: NarrationRunResponse = {
  run_id: "test-chat-run", destination_id: "da-lat", status: "completed", progress: [],
  result: {
    run_id: "test-chat-run", destination_id: "da-lat", status: "completed", language: "vi",
    answer: "Synthetic proposal", insufficient_evidence: false, citations: [], retryable: false, progress: [],
    clarification_options: [], poi_ids: [],
    plan_proposal: {
      plan_count: 1, proposal_id: proposalId, status: "awaiting_approval",
      plans: [{ plan_index: 1, destination_id: "da-lat", destination_name: "Da Lat",
        start_date: "2026-12-20", end_date: "2026-12-20", adults: 2, budget_total_vnd: 5_000_000,
        budget_includes: [], child_heights_cm: [], children_ages: [], defaulted_fields: [],
        interests: [], overridden_fields: [], preferred_poi_ids: [] }]
    }
  }
};
const guideEntry: GuideEntryDetail = {
  doc_id: "synthetic-entry", destination_id: "da-lat", title: "Datanla", poi_id: poiId,
  available_languages: ["vi"], language: "vi", kind: "poi", sections: [], sources: []
};
const approval = `chat-plan-approve-${proposalId}`;
const cancellation = `chat-plan-cancel-${proposalId}`;

function makeApi() {
  return {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    listGuideEntries: jest.fn().mockResolvedValue({ items: [] }),
    getGuideEntry: jest.fn().mockResolvedValue(guideEntry),
    listAgentSessions: jest.fn().mockResolvedValue({ items: [session] }),
    createAgentSession: jest.fn().mockResolvedValue(session),
    createTripAssistantSession: jest.fn().mockImplementation(async (tripId: string) => ({ ...session, trip_id: tripId })),
    getAgentSession: jest.fn().mockResolvedValue(session),
    listSessionMessages: jest.fn().mockResolvedValue({ items: [] }),
    startNarrationRun: jest.fn().mockResolvedValue(proposalRun),
    getNarrationRun: jest.fn()
  };
}

function navigation() {
  return {
    navigate: jest.fn(), push: jest.fn(), goBack: jest.fn(), getParent: jest.fn(),
    canGoBack: jest.fn().mockReturnValue(true), setOptions: jest.fn(), addListener: jest.fn().mockReturnValue(jest.fn())
  };
}

function mount(api: ReturnType<typeof makeApi>, element: ReactElement) {
  return render(<AuthProvider api={api as unknown as TourGuideApi}>{element}</AuthProvider>);
}

async function send() {
  fireEvent.changeText(await screen.findByLabelText("Câu hỏi về địa điểm"), "Synthetic chat question");
  await waitFor(() => expect(screen.getByTestId("narration-send")).toBeEnabled());
  await act(async () => { fireEvent.press(screen.getByTestId("narration-send")); });
}

async function assertChatIntent(api: ReturnType<typeof makeApi>, intent: "knowledge" | "auto") {
  await send();
  expect(await screen.findByText("Synthetic proposal")).toBeVisible();
  expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ intent }));
  if (intent === "auto") {
    expect(screen.getByTestId(approval)).toBeEnabled();
    expect(screen.getByTestId(cancellation)).toBeEnabled();
  } else {
    expect(screen.queryByTestId(approval)).toBeNull();
    expect(screen.queryByTestId(cancellation)).toBeNull();
  }
}

type ChatProps = ComponentProps<typeof NarrationChatScreen>;

function chat(params: ChatProps["route"]["params"]): ReactElement {
  return <NarrationChatScreen route={{ key: "chat", name: "NarrationChat", params }}
    navigation={navigation() as unknown as ChatProps["navigation"]} />;
}

it.each(["GuideList", "GuideDetail", "NarrationReader", "ItineraryResult"] as const)(
  "%s opens knowledge-only POI chat with proposal controls hidden", async (source) => {
    const api = makeApi();
    const nav = navigation();
    let sourceScreen: ReactElement;
    let launchLabel: string;
    switch (source) {
      case "GuideList":
        sourceScreen = <GuideListScreen route={{ key: source, name: source }}
          navigation={nav as unknown as ComponentProps<typeof GuideListScreen>["navigation"]} />;
        launchLabel = "Hỏi đáp địa điểm";
        break;
      case "GuideDetail":
        sourceScreen = <GuideDetailScreen route={{ key: source, name: source, params: { docId: guideEntry.doc_id, destinationId: "da-lat" } }}
          navigation={nav as unknown as ComponentProps<typeof GuideDetailScreen>["navigation"]} />;
        launchLabel = "Đặt câu hỏi về địa điểm";
        break;
      case "NarrationReader":
        sourceScreen = <NarrationReaderScreen route={{ key: source, name: source, params: { poiId, destinationId: "da-lat", title: "Datanla" } }}
          navigation={nav as unknown as ComponentProps<typeof NarrationReaderScreen>["navigation"]} />;
        launchLabel = "Hỏi thêm về Datanla";
        break;
      case "ItineraryResult": {
        const itinerary = getItineraryFixture();
        sourceScreen = <TripDraftProvider initialDraft={{ ...emptyDraft, itinerary }}>
          <ItineraryResultScreen route={{ key: source, name: source, params: { tripId: itinerary.trip_id } }}
            navigation={nav as unknown as ComponentProps<typeof ItineraryResultScreen>["navigation"]} />
        </TripDraftProvider>;
        launchLabel = "Hỏi về địa điểm này";
        break;
      }
    }
    const sourceView = mount(api, sourceScreen);
    if (source === "ItineraryResult") {
      const [firstSlot] = await screen.findAllByTestId("timeline-slot-card");
      fireEvent.press(firstSlot);
    }
    if (source === "NarrationReader") {
      await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Tạo thuyết minh" })); });
      await screen.findByText("Synthetic proposal");
      expect(api.startNarrationRun).toHaveBeenLastCalledWith(expect.objectContaining({ intent: "knowledge" }));
      expect(screen.queryByTestId(approval)).toBeNull();
    }
    fireEvent.press(await screen.findByRole("button", { name: launchLabel }));
    expect(nav.navigate).toHaveBeenCalledWith("NarrationChat", expect.any(Object));
    const [, params] = nav.navigate.mock.lastCall as [string, ChatProps["route"]["params"]];
    sourceView.unmount();
    mount(api, chat(params));
    await assertChatIntent(api, "knowledge");
  }
);

it("TripAssistant sends knowledge intent and hides proposal controls", async () => {
  const api = makeApi();
  mount(api, <TripNarrationScreen route={{ key: "trip-chat", name: "TripAssistant", params: { tripId: "saved-trip", destinationId: "da-lat" } }}
    navigation={navigation() as unknown as ComponentProps<typeof TripNarrationScreen>["navigation"]} />);
  await assertChatIntent(api, "knowledge");
  expect(api.createTripAssistantSession).toHaveBeenCalledWith("saved-trip", expect.any(Object));
});

it("AgentSessions routes new general chat to AssistantChat and legacy general chat to read-only history", async () => {
  const api = makeApi();
  api.listAgentSessions.mockResolvedValue({
    items: [{ ...session, kind: "place_qa", legacy_general_chat: true }]
  });
  api.getAgentSession.mockResolvedValue({ ...session, kind: "place_qa", legacy_general_chat: true });
  api.listSessionMessages.mockResolvedValue({
    items: [{
      message_id: "prior-general-question", agent_session_id: session.agent_session_id, role: "user",
      content: "Synthetic previous question", created_at: stamp, citations_json: [],
      metadata_json: { request_intent: "auto" }
    }]
  });

  const nav = navigation();
  const sourceView = mount(api, <AgentSessionsScreen route={{ key: "sessions", name: "AgentSessions" }}
    navigation={nav as unknown as ComponentProps<typeof AgentSessionsScreen>["navigation"]} />);

  fireEvent.press(await screen.findByRole("button", { name: "Cuộc trò chuyện mới" }));
  expect(nav.push).toHaveBeenCalledWith("AssistantChat", undefined);

  fireEvent.press(await screen.findByText(session.title));
  expect(nav.navigate).toHaveBeenCalledWith(
    "NarrationChat",
    expect.objectContaining({ chatIntent: "knowledge", legacyGeneralChat: true })
  );
  const [, params] = nav.navigate.mock.lastCall as [string, ChatProps["route"]["params"]];
  sourceView.unmount();

  mount(api, chat(params));
  expect(await screen.findByText("Synthetic previous question")).toBeTruthy();
  expect(await screen.findByTestId("legacy-general-chat-banner")).toBeTruthy();
  expect(screen.getByTestId("open-new-assistant-chat")).toBeTruthy();
  expect(screen.queryByTestId("narration-send")).toBeNull();
});

it.each([
  ["knowledge", "retrieving", 195_000], ["auto", "proposing_plan", 195_000]
] as const)("%s polling at %s accepts %i ms, then expires", async (intent, stage, milliseconds) => {
  const api = makeApi();
  const pending: NarrationRunResponse = { run_id: "pending", destination_id: "da-lat", status: "running", current_stage: stage, progress: [] };
  api.startNarrationRun.mockResolvedValue(pending);
  api.getNarrationRun.mockResolvedValue(pending);
  mount(api, chat({ chatIntent: intent }));
  fireEvent.changeText(await screen.findByLabelText("Câu hỏi về địa điểm"), "Synthetic chat question");
  await waitFor(() => expect(screen.getByTestId("narration-send")).toBeEnabled());
  jest.useFakeTimers();
  try {
    const start = Date.now();
    await act(async () => { fireEvent.press(screen.getByTestId("narration-send")); });
    jest.setSystemTime(start + milliseconds - 650);
    await act(async () => { await jest.advanceTimersByTimeAsync(650); });
    expect(api.getNarrationRun).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/Chưa kết nối được dịch vụ trả lời/)).toBeNull();
    jest.setSystemTime(start + milliseconds - 649);
    await act(async () => { await jest.advanceTimersByTimeAsync(650); });
    expect(api.getNarrationRun).toHaveBeenCalledTimes(2);
    expect(screen.getByText(/Chưa kết nối được dịch vụ trả lời/)).toBeVisible();
    expect(api.startNarrationRun).toHaveBeenCalledTimes(1);
  } finally {
    jest.useRealTimers();
  }
});
