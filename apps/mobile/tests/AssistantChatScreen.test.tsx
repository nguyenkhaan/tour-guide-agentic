import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { AssistantRunResponse, Message } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AssistantChatScreen } from "../src/features/assistant_chat/screens/AssistantChatScreen";
import proposalFixture from "./fixtures/itineraryProposal.json";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";
import { PRIVATE_INPUT_LABEL, PRIVATE_INPUT_PLACEHOLDER } from "../src/features/profile/privateInput";

jest.mock("react-native-safe-area-context", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const mock = require("react-native-safe-area-context/jest/mock").default;
  return { ...mock, useSafeAreaInsets: () => ({ top: 0, right: 0, bottom: 24, left: 0 }) };
});

const NOW = "2026-12-15T00:00:00Z";

function msg(
  id: string,
  role: Message["role"],
  content: string,
  extra: Partial<Message> = {}
): Message {
  return {
    message_id: id,
    agent_session_id: "s-ac-1",
    role,
    content,
    citations_json: [],
    metadata_json: {},
    created_at: NOW,
    ...extra
  } as Message;
}

function assistantRun(
  status: AssistantRunResponse["status"],
  extra: Partial<AssistantRunResponse> = {}
): AssistantRunResponse {
  return {
    run_id: "r-ac-1",
    agent_session_id: "s-ac-1",
    status,
    outcome: status === "completed" ? "greeting" : null,
    destination_id: null,
    steps: [{ stage: "queued", label: null, started_at: NOW }],
    user_message: msg("u-1", "user", "Xin chào"),
    assistant_message:
      status === "completed"
        ? msg("a-1", "assistant", "Chào bạn! Mình có thể hỗ trợ du lịch hôm nay.")
        : null,
    citations: [],
    error: null,
    memory_suggestion: null,
    ...extra
  } as AssistantRunResponse;
}

function makeApi(overrides: Record<string, jest.Mock> = {}) {
  return {
    createAssistantChatSession: jest.fn().mockResolvedValue({
      agent_session_id: "s-ac-1",
      trip_id: null,
      destination_id: null,
      kind: "assistant_chat",
      title: "Trợ lý du lịch",
      summary: null,
      status: "active",
      created_at: NOW,
      updated_at: NOW
    }),
    listSessionMessages: jest.fn().mockResolvedValue({
      items: [],
      has_more: false,
      next_cursor: null
    }),
    startAssistantChatRun: jest.fn().mockResolvedValue(assistantRun("running")),
    getAssistantChatRun: jest.fn().mockResolvedValue(assistantRun("completed")),
    cancelAssistantChatRun: jest.fn().mockResolvedValue(
      assistantRun("cancelled", {
        user_message: msg("u-1", "user", "Xin chào", {
          metadata_json: { run_status: "cancelled" }
        })
      })
    ),
    listAssistantChatTripChoices: jest.fn().mockResolvedValue({
      selection_turn_id: "turn-default",
      cursor: null,
      items: []
    }),
    selectAssistantChatTrip: jest.fn().mockResolvedValue({
      agent_session_id: "s-ac-1",
      trip_id: null,
      destination_id: null,
      kind: "assistant_chat",
      status: "active",
      created_at: NOW,
      updated_at: NOW
    }),
    logout: jest.fn().mockResolvedValue(undefined),
    ...overrides
  };
}

function show(api = makeApi(), params?: { agentSessionId?: string; title?: string }) {
  const navigation = {
    navigate: jest.fn(),
    goBack: jest.fn(),
    canGoBack: () => true,
    addListener: jest.fn(() => jest.fn())
  };
  render(
    <AuthProvider api={api as never}>
      <AssistantChatScreen
        navigation={navigation as never}
        route={{ key: "ac", name: "AssistantChat", params } as never}
      />
    </AuthProvider>
  );
  return { api, navigation };
}

beforeEach(() => jest.useFakeTimers());
afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
});

it("creates an unpinned session on first send, polls until settled, and renders reply", async () => {
  const api = makeApi();
  show(api);

  expect(screen.getByTestId("assistant-chat-empty")).toBeTruthy();
  fireEvent.changeText(screen.getByTestId("companion-input"), "Xin chào");
  fireEvent.press(screen.getByTestId("companion-send"));

  await waitFor(() => expect(api.createAssistantChatSession).toHaveBeenCalledTimes(1));
  expect(api.startAssistantChatRun).toHaveBeenCalledWith(
    "s-ac-1",
    expect.objectContaining({
      content: "Xin chào",
      language: "auto",
      client_turn_id: expect.stringMatching(/^[A-Za-z0-9_-]{8,64}$/)
    })
  );

  await act(async () => {
    jest.advanceTimersByTime(600);
  });

  expect(api.getAssistantChatRun).toHaveBeenCalledWith("s-ac-1", "r-ac-1");
  expect(await screen.findByText("Chào bạn! Mình có thể hỗ trợ du lịch hôm nay.")).toBeTruthy();
});

it("renders verified sources and private placeholder lock bubble cleanly", async () => {
  const api = makeApi({
    listSessionMessages: jest.fn().mockResolvedValue({
      items: [
        msg("a-2", "assistant", "Ga Đà Lạt mở cửa theo nguồn đã xác minh.", {
          citations_json: [
            {
              evidence_id: "get_poi:1",
              source_type: "poi_catalog",
              section: "Ga Đà Lạt · Giờ mở cửa",
              quote: "Mở cửa 07:30 - 17:00",
              source_url: "https://dalat.gov.vn/ga-da-lat",
              source_label: "Backend",
              verified_at: "2026-12-01"
            }
          ]
        }),
        msg("u-2", "user", PRIVATE_INPUT_PLACEHOLDER)
      ],
      has_more: false,
      next_cursor: null
    })
  });
  show(api, { agentSessionId: "s-ac-1" });

  expect(await screen.findByTestId("assistant-private-bubble")).toBeTruthy();
  expect(screen.getByText(PRIVATE_INPUT_LABEL)).toBeTruthy();

  const sourceBtn = await screen.findByTestId("assistant-sources-button");
  // Generic "Backend" label must fall back to verified hostname, never show "Backend".
  expect(screen.queryByText(/Backend/i)).toBeNull();
  expect(screen.getByText(/dalat\.gov\.vn/)).toBeTruthy();
  fireEvent.press(sourceBtn);
  expect(await screen.findByText("Nguồn cho câu trả lời")).toBeTruthy();
  expect(screen.getByText("Mở cửa 07:30 - 17:00")).toBeTruthy();
});

it("handles unauthorized, conflict, and unavailable errors without losing draft", async () => {
  // 1. Unavailable keeps draft text for manual retry
  const apiUnavail = makeApi({
    startAssistantChatRun: jest
      .fn()
      .mockRejectedValue(new ApiClientError("unavailable", "Service unavailable", 503))
  });
  const unavailRender = render(
    <AuthProvider api={apiUnavail as never}>
      <AssistantChatScreen
        navigation={{ navigate: jest.fn(), goBack: jest.fn(), canGoBack: () => true, addListener: jest.fn(() => jest.fn()) } as never}
        route={{ key: "ac-1", name: "AssistantChat", params: { agentSessionId: "s-ac-1" } } as never}
      />
    </AuthProvider>
  );
  await waitFor(() => expect(unavailRender.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(unavailRender.getByTestId("companion-input"), "Gợi ý hành lý");
  fireEvent.press(unavailRender.getByTestId("companion-send"));

  expect(await unavailRender.findByTestId("assistant-chat-notice")).toBeTruthy();
  expect(unavailRender.getByText(/tạm gián đoạn/i)).toBeTruthy();
  expect(unavailRender.getByTestId("companion-input").props.value).toBe("Gợi ý hành lý");
  unavailRender.unmount();

  // 2. Conflict shows conflict notice and reloads session messages
  const apiConflict = makeApi({
    startAssistantChatRun: jest
      .fn()
      .mockRejectedValue(new ApiClientError("conflict", "Already running", 409))
  });
  const conflictRender = render(
    <AuthProvider api={apiConflict as never}>
      <AssistantChatScreen
        navigation={{ navigate: jest.fn(), goBack: jest.fn(), canGoBack: () => true, addListener: jest.fn(() => jest.fn()) } as never}
        route={{ key: "ac-2", name: "AssistantChat", params: { agentSessionId: "s-ac-1" } } as never}
      />
    </AuthProvider>
  );
  await waitFor(() => expect(conflictRender.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(conflictRender.getByTestId("companion-input"), "Xin chào");
  fireEvent.press(conflictRender.getByTestId("companion-send"));

  expect(await conflictRender.findByText(/Đang có lượt trả lời khác/i)).toBeTruthy();
  expect(apiConflict.listSessionMessages).toHaveBeenCalledTimes(2);
  conflictRender.unmount();

  // 3. Unauthorized shows login action
  const apiUnauth = makeApi({
    startAssistantChatRun: jest
      .fn()
      .mockRejectedValue(new ApiClientError("unauthorized", "Expired", 401))
  });
  show(apiUnauth, { agentSessionId: "s-ac-1" });
  await waitFor(() => expect(screen.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(screen.getByTestId("companion-input"), "Xin chào");
  fireEvent.press(screen.getByTestId("companion-send"));

  expect(await screen.findByText(/Phiên đăng nhập đã hết hạn/i)).toBeTruthy();
  expect(screen.getByText("Đăng nhập lại")).toBeTruthy();
});

it("cancels an active run cleanly and never auto-replays POST on cancel or restart (404)", async () => {
  // Case A: Cancel stops run without re-posting
  const apiCancel = makeApi({
    getAssistantChatRun: jest.fn().mockResolvedValue(assistantRun("running"))
  });
  const cancelView = render(
    <AuthProvider api={apiCancel as never}>
      <AssistantChatScreen
        navigation={{ navigate: jest.fn(), goBack: jest.fn(), canGoBack: () => true, addListener: jest.fn(() => jest.fn()) } as never}
        route={{ key: "ac-c", name: "AssistantChat", params: { agentSessionId: "s-ac-1" } } as never}
      />
    </AuthProvider>
  );
  await waitFor(() => expect(cancelView.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(cancelView.getByTestId("companion-input"), "Xin chào");
  fireEvent.press(cancelView.getByTestId("companion-send"));

  const stopBtn = await cancelView.findByTestId("companion-stop");
  fireEvent.press(stopBtn);

  await waitFor(() => expect(apiCancel.cancelAssistantChatRun).toHaveBeenCalledWith("s-ac-1", "r-ac-1"));
  expect(await cancelView.findByText("Đã dừng")).toBeTruthy();
  expect(apiCancel.startAssistantChatRun).toHaveBeenCalledTimes(1);
  cancelView.unmount();

  // Case B: Worker restart (404 during poll) reports interrupted and NEVER auto-replays POST
  const apiRestart = makeApi({
    getAssistantChatRun: jest
      .fn()
      .mockRejectedValue(new ApiClientError("unexpected", "Expired", 404))
  });
  show(apiRestart, { agentSessionId: "s-ac-1" });
  await waitFor(() => expect(screen.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(screen.getByTestId("companion-input"), "Xin chào");
  fireEvent.press(screen.getByTestId("companion-send"));
  await waitFor(() => expect(apiRestart.startAssistantChatRun).toHaveBeenCalledTimes(1));

  await act(async () => {
    jest.advanceTimersByTime(600);
  });

  expect(await screen.findByText(/Lượt trả lời bị gián đoạn/i)).toBeTruthy();
  // Critical invariant: startAssistantChatRun must NOT be re-invoked automatically after 404!
  expect(apiRestart.startAssistantChatRun).toHaveBeenCalledTimes(1);
});

it("renders trip choices with destination/dates to disambiguate duplicates and sends structured selection without showing details first", async () => {
  const tripChoices = {
    selection_turn_id: "turn-sel-001",
    cursor: "cursor-page-2",
    items: [
      {
        trip_id: "trip-1",
        title: "Chuyến Đà Lạt",
        destination_id: "da-lat",
        start_date: "2026-12-20",
        end_date: "2026-12-22"
      },
      {
        trip_id: "trip-2",
        title: "Chuyến Đà Lạt",
        destination_id: "da-lat",
        start_date: "2027-01-10",
        end_date: "2027-01-12"
      }
    ]
  };
  const api = makeApi({
    listSessionMessages: jest.fn().mockResolvedValue({
      items: [
        msg("a-sel", "assistant", "Mình tìm thấy nhiều chuyến đi phù hợp.", {
          metadata_json: { trip_choices: tripChoices }
        })
      ],
      has_more: false,
      next_cursor: null
    }),
    listAssistantChatTripChoices: jest.fn().mockResolvedValue({
      selection_turn_id: "turn-sel-001",
      cursor: null,
      items: [
        {
          trip_id: "trip-3",
          title: "Chuyến Nha Trang",
          destination_id: "nha-trang",
          start_date: "2027-02-01",
          end_date: "2027-02-03"
        }
      ]
    }),
    selectAssistantChatTrip: jest.fn().mockResolvedValue({
      agent_session_id: "s-ac-1",
      trip_id: null,
      destination_id: null,
      kind: "assistant_chat",
      status: "active",
      created_at: NOW,
      updated_at: NOW
    })
  });

  show(api, { agentSessionId: "s-ac-1" });

  expect(await screen.findByTestId("assistant-trip-choices")).toBeTruthy();
  // Both duplicate-title trips are disambiguated by their dates + destination.
  expect(screen.getByText(/2026-12-20 → 2026-12-22/)).toBeTruthy();
  expect(screen.getByText(/2027-01-10 → 2027-01-12/)).toBeTruthy();
  // No trip detail banner is rendered before selection.
  expect(screen.queryByTestId("assistant-selected-trip-banner")).toBeNull();

  // Load page 2 via cursor pagination.
  fireEvent.press(screen.getByTestId("assistant-trip-choices-more"));
  await waitFor(() =>
    expect(api.listAssistantChatTripChoices).toHaveBeenCalledWith("s-ac-1", {
      cursor: "cursor-page-2"
    })
  );
  expect(await screen.findByText("Chuyến Nha Trang")).toBeTruthy();

  // Selecting sends structured action ONLY — never fakes a chat message via startAssistantChatRun!
  fireEvent.press(screen.getByTestId("assistant-trip-choice-trip-3"));
  await waitFor(() =>
    expect(api.selectAssistantChatTrip).toHaveBeenCalledWith("s-ac-1", {
      selection_turn_id: "turn-sel-001",
      trip_id: "trip-3"
    })
  );
  expect(api.startAssistantChatRun).not.toHaveBeenCalled();
  expect(await screen.findByTestId("assistant-selected-trip-banner")).toBeTruthy();
  expect(screen.getByText(/Đang xem: Chuyến Nha Trang/)).toBeTruthy();
});

it("shows stale selection notice on 409 conflict when trip choice expires", async () => {
  const api = makeApi({
    listSessionMessages: jest.fn().mockResolvedValue({
      items: [
        msg("a-stale", "assistant", "Hãy chọn chuyến đi:", {
          metadata_json: {
            trip_choices: {
              selection_turn_id: "turn-stale-001",
              cursor: null,
              items: [
                {
                  trip_id: "trip-1",
                  title: "Đà Lạt cuối tuần",
                  destination_id: "da-lat",
                  start_date: "2026-12-20",
                  end_date: "2026-12-22"
                }
              ]
            }
          }
        })
      ],
      has_more: false,
      next_cursor: null
    }),
    selectAssistantChatTrip: jest
      .fn()
      .mockRejectedValue(new ApiClientError("conflict", "Selection stale", 409))
  });

  show(api, { agentSessionId: "s-ac-1" });
  const card = await screen.findByTestId("assistant-trip-choice-trip-1");
  fireEvent.press(card);

  expect(await screen.findByText(/Danh sách chuyến đã hết hạn hoặc thay đổi/i)).toBeTruthy();
  expect(screen.queryByTestId("assistant-selected-trip-banner")).toBeNull();
});

it("renders an update itinerary proposal card in assistant chat and confirms only via explicit button", async () => {
  const proposal = {
    ...proposalFixture,
    operation: "update",
    status: "awaiting_confirmation",
    base_version: 2,
    target_trip_id: "trip-edit-1",
    expires_at: new Date(Date.now() + 60_000).toISOString()
  };
  const confirm = jest.fn().mockResolvedValue({
    proposal: { ...proposal, status: "applied", result_trip_id: "trip-edit-1", result_trip_version: 3 }
  });
  const api = makeApi({
    listSessionMessages: jest.fn().mockResolvedValue({
      items: [
        msg("a-upd", "assistant", "Hãy xem phần thay đổi lịch trình bên dưới.", {
          itinerary_proposal: proposal
        } as Partial<Message>)
      ],
      has_more: false,
      next_cursor: null
    }),
    getItineraryProposal: jest.fn().mockResolvedValue(proposal),
    confirmItineraryProposal: confirm
  });

  show(api, { agentSessionId: "s-ac-1" });
  expect(await screen.findByTestId("itinerary-update-diff")).toBeTruthy();
  expect(screen.getByText("Thay đổi lịch trình · phiên bản gốc 2")).toBeTruthy();
  expect(confirm).not.toHaveBeenCalled();

  await act(async () => {
    fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" }));
  });
  expect(confirm).toHaveBeenCalledWith(
    proposal.session_id,
    proposal.proposal_id,
    expect.objectContaining({ revision: proposal.revision, digest: proposal.digest })
  );
  expect(api.startAssistantChatRun).not.toHaveBeenCalled();
  expect(await screen.findByText("Đã lưu thay đổi lịch trình.")).toBeTruthy();
});

it("shows inline memory suggestion only AFTER completed answer and keeps decline separate from itinerary confirmation", async () => {
  const memProposal = memoryProposal({
    value: { preference: "like", cuisine_or_dish: "ăn chay" }
  });
  const itinProposal = {
    ...proposalFixture,
    operation: "update",
    status: "awaiting_confirmation",
    base_version: 2,
    target_trip_id: "trip-edit-1",
    expires_at: new Date(Date.now() + 60_000).toISOString()
  };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  const cancelItinerary = jest.fn();
  const api = makeApi({
    startAssistantChatRun: jest.fn().mockResolvedValue(
      assistantRun("running", { memory_suggestion: null })
    ),
    getAssistantChatRun: jest.fn().mockResolvedValue(
      assistantRun("completed", {
        assistant_message: msg("a-mem-1", "assistant", "Mình gợi ý các quán chay ở Đà Lạt.", {
          itinerary_proposal: itinProposal
        } as Partial<Message>),
        memory_suggestion: memorySuggestion(memProposal)
      })
    ),
    getItineraryProposal: jest.fn().mockResolvedValue(itinProposal),
    cancelItineraryProposal: cancelItinerary
  });

  show(api, { agentSessionId: "s-ac-1" });
  await waitFor(() => expect(screen.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(screen.getByTestId("companion-input"), "Tôi thích ăn chay");
  await act(async () => { fireEvent.press(screen.getByTestId("companion-send")); });

  // While running, answer has not arrived -> NO memory suggestion row!
  expect(screen.queryByTestId("memory-suggestion-row")).toBeNull();

  // After polling settles, completed answer renders first and inline MemorySuggestionRow appears below it.
  await act(async () => { jest.advanceTimersByTime(600); });
  expect(await screen.findByText("Mình gợi ý các quán chay ở Đà Lạt.")).toBeTruthy();
  expect(await screen.findByTestId("memory-suggestion-row")).toBeTruthy();
  expect(screen.getByText(/Tôi thấy bạn thích ăn chay/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Lưu sở thích" })).toBeTruthy();

  // Declining memory suggestion calls DELETE /api/memory/proposals/{id} and does NOT cancel itinerary!
  await act(async () => {
    fireEvent.press(screen.getByRole("button", { name: "Hủy lưu sở thích" }));
  });
  expect(await screen.findByText("Đã hủy lưu sở thích.")).toBeTruthy();
  expect(cancelItinerary).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" })).toBeTruthy();
  const memoryDeletes = fetchSpy.mock.calls
    .flatMap(([input]) => (input instanceof Request ? [input] : []))
    .filter((req) => new URL(req.url).pathname === `/api/memory/proposals/${memProposal.proposal_id}`);
  expect(memoryDeletes.map((req) => req.method)).toEqual(["DELETE"]);
});

it("requires separate consent dialog before saving sensitive memory suggestion in assistant chat", async () => {
  const sensitiveProposal = memoryProposal({
    kind: "dietary_allergy",
    sensitivity: "sensitive",
    requires_sensitive_consent: true,
    retention_days: 30,
    value: { item: "peanut", label_vi: "đậu phộng", severity: "high", note: null }
  });
  const fetchSpy = jest.spyOn(global, "fetch");
  const api = makeApi({
    startAssistantChatRun: jest.fn().mockResolvedValue(
      assistantRun("completed", {
        assistant_message: msg("a-sens-1", "assistant", "Tôi đã ẩn thông tin sức khỏe nhạy cảm."),
        memory_suggestion: memorySuggestion(sensitiveProposal)
      })
    )
  });

  show(api, { agentSessionId: "s-ac-1" });
  await waitFor(() => expect(screen.getByTestId("companion-input")).toBeTruthy());
  fireEvent.changeText(screen.getByTestId("companion-input"), "Tôi bị dị ứng đậu phộng");
  await act(async () => { fireEvent.press(screen.getByTestId("companion-send")); });

  expect(await screen.findByText("Tôi đã ẩn thông tin sức khỏe nhạy cảm.")).toBeTruthy();
  expect(await screen.findByText(/Lưu tối đa 30 ngày · cần xác nhận riêng/)).toBeTruthy();

  // Pressing Save opens MemorySuggestionDialog instead of directly confirming!
  fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));
  expect(await screen.findByTestId("memory-suggestion-dialog")).toBeTruthy();
  const confirmCalls = fetchSpy.mock.calls
    .flatMap(([input]) => (input instanceof Request ? [input] : []))
    .filter((req) => req.url.includes("/confirm"));
  expect(confirmCalls).toHaveLength(0);
});
