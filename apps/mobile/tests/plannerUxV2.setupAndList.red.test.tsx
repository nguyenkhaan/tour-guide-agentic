import React from "react";
import * as ReactNative from "react-native";
import { StyleSheet } from "react-native";
import { CommonActions } from "@react-navigation/native";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type {
  DestinationCatalog,
  TourGuideApi,
  TripApi,
  TripProfileResponse,
  TripResponse,
  UserProfile
} from "../src/api/client/tourGuideApi";
import { CalendarView } from "../src/components/trip/CalendarView";
import { AuthProvider } from "../src/features/auth/AuthContext";
import {
  PlansListScreen,
  type PlansListScreenProps
} from "../src/features/trip/screens/PlansListScreen";
import { TripBasicScreen } from "../src/features/trip/screens/TripBasicScreen";
import { emptyDraft, TripDraftProvider, type TripDraft } from "../src/features/trip/TripDraftContext";
import { TripSuggestionsScreen } from "../src/features/trip/screens/TripSuggestionsScreen";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import { startTripFlow } from "../src/navigation/footerNavigation";

type PlansApi = NonNullable<PlansListScreenProps["apiOverride"]>;

const sampleProfile: UserProfile = {
  display_name: "Minh Anh",
  default_budget_vnd: 4_500_000,
  locale: "vi",
  preferences_json: {
    pace: "relaxed",
    interests: ["cafe", "food"],
    custom_interests: ["chụp ảnh film"],
    transport: "motorbike",
    travelers: { adults: 3, children: [6] },
    notes: "Ưu tiên gần trung tâm"
  },
  created_at: "2026-11-12T00:00:00Z",
  updated_at: "2026-11-13T00:00:00Z"
};

const sampleDestinations: DestinationCatalog = { items: mockDestinationCatalog };

const readyProfileResponse: TripProfileResponse = {
  trip_id: "trip-ready-1",
  run_id: "run-ready-1",
  agent_session_id: null,
  destination_id: "da-lat",
  title: null,
  status: "ready_for_plan",
  version: 1,
  profile: {
    destination_id: "da-lat",
    requested_destination: null,
    start_date: "2026-12-20",
    end_date: "2026-12-22",
    travelers: { adults: 3, children: [6], mobility_notes: null },
    budget_vnd: { total: 4_500_000, includes: [] },
    interests: ["cafe", "food"],
    pace: "relaxed",
    transport: "motorbike",
    language: "vi",
    hard_constraints: [],
    missing_info: [],
    route: "plan"
  },
  clarification_questions: []
};

const structuredAskResponse: TripProfileResponse = {
  ...readyProfileResponse,
  trip_id: "trip-ask-1",
  status: "clarifying",
  profile: {
    ...readyProfileResponse.profile,
    budget_vnd: { total: null, includes: [] },
    missing_info: ["budget"],
    route: "ask_user"
  },
  clarification_questions: [
    {
      question_id: "q-budget",
      field: "budget",
      prompt: "Ngân sách dự kiến cho chuyến đi là bao nhiêu?",
      answer_type: "integer",
      required: true,
      suggested_options: ["3.000.000 VNĐ", "5.000.000 VNĐ", "8.000.000 VNĐ"],
      allow_custom_input: true
    } as unknown as NonNullable<TripProfileResponse["clarification_questions"]>[number]
  ]
};

function createFullApiMock(overrides: Partial<jest.Mocked<TourGuideApi>> = {}): jest.Mocked<TourGuideApi> {
  return {
    getLiveness: jest.fn(),
    getSession: jest.fn(),
    register: jest.fn(),
    login: jest.fn(),
    requestPasswordReset: jest.fn(),
    verifyPasswordReset: jest.fn(),
    confirmPasswordReset: jest.fn(),
    refresh: jest.fn(),
    logout: jest.fn(),
    getDestinations: jest.fn().mockResolvedValue(sampleDestinations),
    getDestinationPois: jest.fn(),
    getDestinationRoutePaths: jest.fn(),
    getDestinationWeather: jest.fn(),
    getTrip: jest.fn(),
    listTrips: jest.fn().mockResolvedValue({ items: [] }),
    deleteTrip: jest.fn().mockResolvedValue(undefined),
    createTrip: jest.fn(),
    updateTrip: jest.fn(),
    createTripProfile: jest.fn().mockResolvedValue(readyProfileResponse),
    updateTripProfile: jest.fn().mockResolvedValue({ ...readyProfileResponse, version: 2 }),
    createTripSuggestions: jest.fn(),
    createItinerary: jest.fn(),
    startItineraryRun: jest.fn(),
    getItineraryRunStatus: jest.fn(),
    cancelItineraryRun: jest.fn(),
    narrate: jest.fn(),
    startNarrationRun: jest.fn(),
    getNarrationRun: jest.fn(),
    getProfile: jest.fn().mockResolvedValue(sampleProfile),
    updateProfile: jest.fn().mockImplementation(async (body) => ({
      ...sampleProfile,
      default_budget_vnd:
        body.default_budget_vnd !== undefined
          ? body.default_budget_vnd
          : sampleProfile.default_budget_vnd,
      preferences_json: body.preferences_json ?? sampleProfile.preferences_json
    })),
    listAgentSessions: jest.fn(),
    getAgentSession: jest.fn(),
    createAgentSession: jest.fn(),
    updateAgentSession: jest.fn(),
    deleteAgentSession: jest.fn(),
    listSessionMessages: jest.fn(),
    createSessionMessage: jest.fn(),
    createAssistantChatSession: jest.fn(),
    sendAssistantChatMessage: jest.fn(),
    ...overrides
  };
}

describe("AC 1: No create modal, direct planner setup, DB auto-fill & conditional save default", () => {
  it("routes startTripFlow directly to CreateTrip or TripBasic without opening PlansList modal", () => {
    const parent = { dispatch: jest.fn() };
    const navigation = { getParent: jest.fn(() => parent) };

    startTripFlow(navigation as unknown as Parameters<typeof startTripFlow>[0]);
    const noDestAction = parent.dispatch.mock.calls[0][0]({
      index: 0,
      routes: [{ name: "ExploreTab" }, { name: "PlanTab" }]
    });
    expect(noDestAction.payload.routes[1].state.routes).toEqual([{ name: "CreateTrip" }]);

    parent.dispatch.mockClear();
    startTripFlow(navigation as unknown as Parameters<typeof startTripFlow>[0], "nha-trang");
    const withDestAction = parent.dispatch.mock.calls[0][0]({
      index: 0,
      routes: [{ name: "ExploreTab" }, { name: "PlanTab" }]
    });
    expect(withDestAction).toEqual(
      CommonActions.reset({
        index: 1,
        routes: [
          { name: "ExploreTab" },
          {
            name: "PlanTab",
            state: { stale: true, index: 0, routes: [{ name: "TripBasic" }] }
          }
        ]
      })
    );
  });

  it("PlansListScreen navigates directly to CreateTrip without rendering plan-create-modal", async () => {
    const api = createFullApiMock();
    const plansApi: PlansApi = {
      listTrips: api.listTrips,
      getDestinations: api.getDestinations,
      getProfile: api.getProfile,
      updateProfile: api.updateProfile,
      deleteTrip: api.deleteTrip
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };

    render(
      <AuthProvider api={api}>
        <TripDraftProvider initialDraft={emptyDraft}>
          <PlansListScreen
            navigation={navigation as never}
            route={{ key: "plans", name: "PlansList" } as never}
            apiOverride={plansApi}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    fireEvent.press(await screen.findByTestId("plans-create-btn"));
    expect(screen.queryByTestId("plan-create-modal")).toBeNull();
    expect(navigation.navigate).toHaveBeenCalledWith("CreateTrip");
  }, 15000);

  it("TripBasicScreen auto-fills from GET /api/profile, shows conditional update-profile-defaults-btn only when dirty, and updates PUT /api/profile", async () => {
    const api = createFullApiMock();
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    const initialDraft: TripDraft = {
      ...emptyDraft,
      destination: mockDestinationCatalog[0],
      startDate: "20/12/2099",
      endDate: "22/12/2099"
    };

    render(
      <AuthProvider api={api}>
        <TripDraftProvider initialDraft={initialDraft}>
          <TripBasicScreen
            navigation={navigation as never}
            route={{ key: "trip-basic", name: "TripBasic" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(api.getProfile).toHaveBeenCalledTimes(1));
    expect(await screen.findByDisplayValue(/4.?500.?000/)).toBeTruthy();
    expect(screen.getByDisplayValue("Ưu tiên gần trung tâm")).toBeTruthy();
    expect(screen.queryByTestId("update-profile-defaults-btn")).toBeNull();

    fireEvent.changeText(screen.getByDisplayValue(/4.?500.?000/), "7000000");

    const updateBtn = await screen.findByTestId("update-profile-defaults-btn");
    expect(updateBtn).toBeTruthy();

    fireEvent.press(updateBtn);
    await waitFor(() => expect(api.updateProfile).toHaveBeenCalledTimes(1));
    expect(api.updateProfile.mock.calls[0][0].default_budget_vnd).toBe(7_000_000);
    expect(JSON.stringify(api.updateProfile.mock.calls[0][0])).not.toContain("user_id");
    await waitFor(() => expect(screen.queryByTestId("update-profile-defaults-btn")).toBeNull());
  });

  it("keeps user input when profile defaults arrive after editing begins", async () => {
    let finish!: (profile: UserProfile) => void;
    const api = createFullApiMock({
      getProfile: jest.fn(() => new Promise<UserProfile>((resolve) => { finish = resolve; }))
    });
    render(
      <AuthProvider api={api}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, destination: mockDestinationCatalog[0] }}>
          <TripBasicScreen
            navigation={{ navigate: jest.fn(), goBack: jest.fn() } as never}
            route={{ key: "trip-basic", name: "TripBasic" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );
    fireEvent.changeText(screen.getByLabelText("Ngân sách dự kiến"), "5000000");
    await act(async () => finish(sampleProfile));
    expect(screen.getByLabelText("Ngân sách dự kiến").props.value).toBe("5000000");
  });

  it("TripBasicScreen keeps update-profile-defaults-btn visible and shows error when PUT /api/profile fails (Single-Fault Isolation)", async () => {
    const api = createFullApiMock({
      updateProfile: jest
        .fn()
        .mockRejectedValue(new ApiClientError("unavailable", "Không thể lưu mặc định", 503))
    });
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    const initialDraft: TripDraft = {
      ...emptyDraft,
      destination: mockDestinationCatalog[0],
      startDate: "20/12/2099",
      endDate: "22/12/2099"
    };

    render(
      <AuthProvider api={api}>
        <TripDraftProvider initialDraft={initialDraft}>
          <TripBasicScreen
            navigation={navigation as never}
            route={{ key: "trip-basic", name: "TripBasic" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    const budgetInput = await screen.findByDisplayValue(/4.?500.?000/);
    fireEvent.changeText(budgetInput, "6500000");
    fireEvent.press(await screen.findByTestId("update-profile-defaults-btn"));

    expect(await screen.findByText(/Không thể lưu mặc định/)).toBeTruthy();
    expect(screen.getByTestId("update-profile-defaults-btn")).toBeTruthy();
  });
});

describe("AC 2: Responsive Tablet Datepicker Modal", () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("renders a centered modal card with maxWidth <= 420 on tablet (width >= 600)", () => {
    jest.spyOn(ReactNative, "useWindowDimensions").mockReturnValue({
      width: 768,
      height: 1024,
      scale: 2,
      fontScale: 1
    });

    render(<CalendarView label="ngày khởi hành" onSelect={jest.fn()} value="" />);
    fireEvent.press(screen.getByLabelText("Mở lịch ngày khởi hành"));

    const modalCard = screen.getByTestId("calendar-modal-card");
    const flatStyle = StyleSheet.flatten(modalCard.props.style) as {
      maxWidth?: number;
      width?: number;
    };
    expect(flatStyle.maxWidth).toBeLessThanOrEqual(420);
    expect(flatStyle.maxWidth).toBeGreaterThan(0);
  });
});

describe("AC 3: Conditional Clarification Screen & Sample Options + Custom Input Toggle", () => {
  it("skips TripSuggestions and opens the summary when route === 'plan' and questions are empty", async () => {
    const api = createFullApiMock({
      createTripProfile: jest.fn().mockResolvedValue(readyProfileResponse)
    });
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    const initialDraft: TripDraft = {
      ...emptyDraft,
      destination: mockDestinationCatalog[0],
      startDate: "20/12/2099",
      endDate: "22/12/2099"
    };

    render(
      <AuthProvider api={api}>
        <TripDraftProvider initialDraft={initialDraft}>
          <TripBasicScreen
            navigation={navigation as never}
            route={{ key: "trip-basic", name: "TripBasic" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await screen.findByDisplayValue(/4.?500.?000/);
    fireEvent.press(screen.getByRole("button", { name: "Tiếp tục lập lịch trình" }));

    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("TripProfileSummary"));
    expect(navigation.navigate).not.toHaveBeenCalledWith("TripSuggestions");
    expect(navigation.navigate).not.toHaveBeenCalledWith("PlanGenerating");
  });

  it("renders suggested option chips, hides free-text input until 'Tự nhập câu trả lời' is selected, and opens the summary when ready", async () => {
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn().mockResolvedValue({ ...readyProfileResponse, version: 2 }),
      createItinerary: jest.fn()
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };

    render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip: structuredAskResponse }}>
          <TripSuggestionsScreen
            navigation={navigation as never}
            route={{ key: "suggestions", name: "TripSuggestions" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.getByText("3.000.000 VNĐ")).toBeTruthy();
    expect(screen.getByText("5.000.000 VNĐ")).toBeTruthy();
    expect(screen.getByTestId("clarification-custom-option-q-budget")).toBeTruthy();
    expect(screen.queryByTestId("clarification-custom-input-q-budget")).toBeNull();

    fireEvent.press(screen.getByTestId("clarification-custom-option-q-budget"));
    const customInput = await screen.findByTestId("clarification-custom-input-q-budget");
    fireEvent.changeText(customInput, "6.500.000 VNĐ");
    fireEvent.press(screen.getByRole("button", { name: "Gửi câu trả lời" }));

    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("TripProfileSummary"));
  });
});

describe("AC 5: PlansListScreen Draft-Only Badge, Long-Press Multi-Select Delete & Compact Bar", () => {
  const mixedTrips: TripResponse[] = [
    {
      trip_id: "trip-confirmed-1",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Đà Lạt đã chốt",
      start_date: "2026-12-20",
      end_date: "2026-12-22",
      status: "planned",
      itinerary_confirmation: "confirmed",
      version: 3,
      planner_rounds: 1,
      created_at: "2026-11-15T08:00:00Z",
      updated_at: "2026-11-15T08:10:00Z",
      expires_at: "2026-11-25T08:00:00Z",
      profile: { budget_vnd: { total: 4_500_000 } }
    },
    {
      trip_id: "trip-draft-2",
      destination_id: "nha-trang",
      requested_destination: "Nha Trang",
      title: "Nha Trang bản nháp",
      start_date: "2026-12-26",
      end_date: "2026-12-28",
      status: "draft",
      itinerary_confirmation: "draft",
      version: 1,
      planner_rounds: null,
      created_at: "2026-11-14T09:00:00Z",
      updated_at: "2026-11-14T09:05:00Z",
      expires_at: "2026-11-25T09:00:00Z",
      profile: null
    }
  ];

  it("renders 'Nháp' badge ONLY on drafts, removes per-card delete buttons, and supports long-press select-all bulk delete", async () => {
    const deleteTrip = jest.fn().mockResolvedValue(undefined);
    const api = createFullApiMock({
      listTrips: jest.fn().mockResolvedValue({ items: mixedTrips }),
      deleteTrip
    });
    const plansApi: PlansApi = {
      listTrips: api.listTrips,
      getDestinations: api.getDestinations,
      getProfile: api.getProfile,
      updateProfile: api.updateProfile,
      deleteTrip
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };

    render(
      <AuthProvider api={api}>
        <TripDraftProvider initialDraft={emptyDraft}>
          <PlansListScreen
            navigation={navigation as never}
            route={{ key: "plans", name: "PlansList" } as never}
            apiOverride={plansApi}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await screen.findByTestId("plan-card-trip-confirmed-1");
    expect(screen.getByTestId("plan-card-trip-draft-2")).toBeTruthy();

    expect(screen.queryByText("Đã xác nhận")).toBeNull();
    expect(screen.getAllByText("Bản nháp")).toHaveLength(1);
    expect(screen.queryByTestId("plan-card-delete-trip-confirmed-1")).toBeNull();
    expect(screen.queryByTestId("plan-card-delete-trip-draft-2")).toBeNull();
    expect(screen.queryByTestId("plan-card-checkbox-trip-confirmed-1")).toBeNull();

    fireEvent(screen.getByTestId("plan-open-trip-confirmed-1"), "longPress");

    expect(await screen.findByTestId("plan-card-checkbox-trip-confirmed-1")).toBeTruthy();
    expect(screen.getByTestId("plan-card-checkbox-trip-draft-2")).toBeTruthy();
    expect(screen.getByTestId("plans-select-all-btn")).toBeTruthy();
    expect(screen.getByTestId("plans-bulk-delete-btn")).toBeTruthy();

    fireEvent.press(screen.getByTestId("plans-select-all-btn"));
    fireEvent.press(screen.getByTestId("plans-bulk-delete-btn"));

    expect(await screen.findByTestId("plans-list-delete-modal")).toBeTruthy();
    fireEvent.press(screen.getByTestId("plans-list-delete-confirm-btn"));

    await waitFor(() => expect(deleteTrip).toHaveBeenCalledTimes(2));
    expect(deleteTrip).toHaveBeenCalledWith("trip-confirmed-1");
    expect(deleteTrip).toHaveBeenCalledWith("trip-draft-2");
    await waitFor(() => expect(screen.queryByTestId("plan-card-trip-confirmed-1")).toBeNull());
    expect(screen.queryByTestId("plan-card-trip-draft-2")).toBeNull();
  });
});
