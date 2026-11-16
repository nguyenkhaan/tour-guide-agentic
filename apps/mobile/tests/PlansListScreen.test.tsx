import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type {
  DestinationCatalog,
  TourGuideApi,
  TripListResponse,
  TripResponse,
  UserProfile
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ProfileScreen } from "../src/features/profile/ProfileScreen";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import {
  PlansListScreen,
  type PlansListScreenProps
} from "../src/features/trip/PlansListScreen";
import {
  emptyDraft,
  TripDraftProvider,
  useTripDraft,
  type TripDraft
} from "../src/features/trip/TripDraftContext";
import type { RootStackParamList } from "../src/navigation/types";

type PlansApi = NonNullable<PlansListScreenProps["apiOverride"]>;

const sampleProfile: UserProfile = {
  display_name: "Minh Anh",
  default_budget_vnd: 4_500_000,
  locale: "vi",
  preferences_json: {
    pace: "relaxed",
    interests: ["cafe", "food"],
    transport: "motorbike",
    travelers: { adults: 3, children: [] },
    notes: "Tránh giờ cao điểm"
  },
  created_at: "2026-11-12T00:00:00Z",
  updated_at: "2026-11-13T00:00:00Z"
};

const sampleDestinations: DestinationCatalog = {
  items: mockDestinationCatalog
};

const sampleTrips: TripResponse[] = [
  {
    trip_id: "trip-dl-1",
    destination_id: "da-lat",
    requested_destination: "Đà Lạt",
    title: "Nghỉ dưỡng Đà Lạt 3N2Đ",
    start_date: "2026-12-20",
    end_date: "2026-12-22",
    status: "planned",
    version: 3,
    planner_rounds: 2,
    created_at: "2026-11-13T08:00:00Z",
    updated_at: "2026-11-13T08:10:00Z",
    expires_at: "2026-11-20T08:00:00Z",
    profile: { budget_vnd: { total: 4_500_000 } }
  },
  {
    trip_id: "trip-nt-2",
    destination_id: "nha-trang",
    requested_destination: "Nha Trang",
    title: "Biển Nha Trang cuối tuần",
    start_date: "2026-12-26",
    end_date: "2026-12-28",
    status: "draft",
    version: 1,
    planner_rounds: null,
    created_at: "2026-11-13T09:00:00Z",
    updated_at: "2026-11-13T09:05:00Z",
    expires_at: "2026-11-20T09:00:00Z",
    profile: null
  }
];

function createPlansApi(overrides: Partial<jest.Mocked<PlansApi>> = {}): jest.Mocked<PlansApi> {
  return {
    listTrips: jest.fn<ReturnType<PlansApi["listTrips"]>, Parameters<PlansApi["listTrips"]>>().mockResolvedValue({ items: [] }),
    getDestinations: jest.fn<ReturnType<PlansApi["getDestinations"]>, Parameters<PlansApi["getDestinations"]>>().mockResolvedValue(sampleDestinations),
    getProfile: jest.fn<ReturnType<PlansApi["getProfile"]>, Parameters<PlansApi["getProfile"]>>().mockResolvedValue(sampleProfile),
    updateProfile: jest.fn<ReturnType<PlansApi["updateProfile"]>, Parameters<PlansApi["updateProfile"]>>().mockImplementation(async (body) => ({
      ...sampleProfile,
      default_budget_vnd:
        body.default_budget_vnd !== undefined
          ? body.default_budget_vnd
          : sampleProfile.default_budget_vnd,
      preferences_json: body.preferences_json ?? sampleProfile.preferences_json
    })),
    ...overrides
  };
}

function createFullApiMock(plansApi: jest.Mocked<PlansApi>): jest.Mocked<TourGuideApi> {
  return {
    getLiveness: jest.fn(),
    getSession: jest.fn(),
    register: jest.fn(),
    login: jest.fn(),
    refresh: jest.fn(),
    logout: jest.fn(),
    getDestinations: plansApi.getDestinations,
    getDestinationPois: jest.fn(),
    getDestinationRoutePaths: jest.fn(),
    getDestinationWeather: jest.fn(),
    getTrip: jest.fn(),
    listTrips: plansApi.listTrips,
    deleteTrip: jest.fn(),
    createTrip: jest.fn(),
    updateTrip: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createTripSuggestions: jest.fn(),
    createItinerary: jest.fn(),
    startItineraryRun: jest.fn(),
    getItineraryRunStatus: jest.fn(),
    cancelItineraryRun: jest.fn(),
    narrate: jest.fn(),
    getProfile: plansApi.getProfile,
    updateProfile: plansApi.updateProfile,
    listAgentSessions: jest.fn(),
    getAgentSession: jest.fn(),
    createAgentSession: jest.fn(),
    updateAgentSession: jest.fn(),
    deleteAgentSession: jest.fn(),
    listSessionMessages: jest.fn(),
    createSessionMessage: jest.fn()
  };
}

function toggleSwitchOrCheckbox(element: ReturnType<typeof screen.getByTestId>, nextValue: boolean) {
  if (typeof element.props.onValueChange === "function") {
    fireEvent(element, "valueChange", nextValue);
  } else {
    fireEvent.press(element);
  }
}

function renderPlansList(
  api: jest.Mocked<PlansApi>,
  options: {
    routeParams?: RootStackParamList["PlansList"];
    initialOpenCreate?: boolean;
    preselectedDestinationId?: string;
    onDraftChange?: (draft: TripDraft) => void;
  } = {}
) {
  const navigation = {
    navigate: jest.fn(),
    goBack: jest.fn(),
    replace: jest.fn()
  };

  const DraftObserver = () => {
    const { draft } = useTripDraft();
    React.useEffect(() => {
      options.onDraftChange?.(draft);
    }, [draft]);
    return null;
  };

  const fullApi = createFullApiMock(api);

  render(
    <AuthProvider api={fullApi}>
      <TripDraftProvider initialDraft={emptyDraft}>
        <DraftObserver />
        <PlansListScreen
          navigation={navigation as never}
          route={{
            key: "plans-list",
            name: "PlansList",
            params: options.routeParams
          } as never}
          apiOverride={api}
          initialOpenCreate={options.initialOpenCreate}
          preselectedDestinationId={options.preselectedDestinationId}
        />
      </TripDraftProvider>
    </AuthProvider>
  );

  return { navigation, api };
}

describe("PlansListScreen", () => {
  it("renders empty state and create CTA when GET /api/trips returns zero items (AC 1)", async () => {
    const api = createPlansApi({ listTrips: jest.fn().mockResolvedValue({ items: [] }) });
    renderPlansList(api);

    expect(await screen.findByTestId("plans-list-screen")).toBeTruthy();
    expect(await screen.findByTestId("plans-empty-state")).toBeTruthy();
    expect(screen.getByText("Danh sách kế hoạch đang trống")).toBeTruthy();
    expect(screen.getByTestId("plans-create-btn")).toBeTruthy();
    expect(screen.getByTestId("bottom-tab-plan")).toBeTruthy();
  });

  it("handles loading, 401 unauthorized, and 503 unavailable without false empty state (AC 1)", async () => {
    let resolvePending: (value: TripListResponse) => void = () => undefined;
    const pendingApi = createPlansApi({
      listTrips: jest.fn(() => new Promise<TripListResponse>((resolve) => (resolvePending = resolve)))
    });
    renderPlansList(pendingApi);
    expect(screen.queryByTestId("plans-empty-state")).toBeNull();
    resolvePending({ items: [] });
    expect(await screen.findByTestId("plans-empty-state")).toBeTruthy();

    const unauthorizedApi = createPlansApi({
      listTrips: jest
        .fn()
        .mockRejectedValue(new ApiClientError("unauthorized", "Phiên đăng nhập đã hết hạn", 401))
    });
    renderPlansList(unauthorizedApi);
    expect(await screen.findByText(/Phiên đăng nhập đã hết hạn|đăng nhập/i)).toBeTruthy();
    expect(screen.queryByTestId("plans-empty-state")).toBeNull();

    const unavailableApi = createPlansApi({
      listTrips: jest
        .fn()
        .mockRejectedValue(new ApiClientError("unavailable", "Không thể kết nối máy chủ", 503))
    });
    renderPlansList(unavailableApi);
    expect(await screen.findByText(/Không thể kết nối máy chủ|Thử lại/i)).toBeTruthy();
    expect(screen.queryByTestId("plans-empty-state")).toBeNull();
  });

  it("lists user trips and opens ItineraryResult with { tripId } when a plan card is tapped (AC 2)", async () => {
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips })
    });
    const { navigation } = renderPlansList(api);

    const daLatCard = await screen.findByTestId("plan-card-trip-dl-1");
    expect(screen.getByTestId("plan-card-trip-nt-2")).toBeTruthy();
    expect(screen.getByText(/Nghỉ dưỡng Đà Lạt 3N2Đ/)).toBeTruthy();
    expect(screen.getByText(/Biển Nha Trang cuối tuần/)).toBeTruthy();

    fireEvent.press(daLatCard);

    expect(navigation.navigate).toHaveBeenCalledWith("ItineraryResult", {
      tripId: "trip-dl-1"
    });
  });

  it("opens create modal with supported destinations & profile prefill, applying edits only to draft when save-default is OFF (AC 3)", async () => {
    const api = createPlansApi();
    let latestDraft: TripDraft = emptyDraft;
    const { navigation } = renderPlansList(api, {
      onDraftChange: (d) => {
        latestDraft = d;
      }
    });

    fireEvent.press(await screen.findByTestId("plans-create-btn"));

    expect(await screen.findByTestId("plan-create-modal")).toBeTruthy();
    expect(await screen.findByTestId("plan-create-dest-da-lat")).toBeTruthy();
    expect(screen.getByTestId("plan-create-dest-nha-trang")).toBeTruthy();
    expect(screen.getByTestId("plan-create-profile-section")).toBeTruthy();
    expect(screen.getByTestId("save-profile-default-toggle")).toBeTruthy();

    // Budget is pre-filled from GET /api/profile (4_500_000) and editable
    const budgetInput = await screen.findByDisplayValue(/4.?500.?000/);
    fireEvent.changeText(budgetInput, "7000000");

    // Select destination and confirm with save-default OFF
    fireEvent.press(screen.getByTestId("plan-create-dest-da-lat"));
    fireEvent.press(screen.getByTestId("plan-create-confirm-btn"));

    await waitFor(() =>
      expect(navigation.navigate).toHaveBeenCalledWith(
        expect.stringMatching(/^(TripBasic|TripPreferences|TripSuggestions|TripProfileSummary)$/)
      )
    );
    expect(api.updateProfile).not.toHaveBeenCalled();
    expect(latestDraft.destination?.destination_id).toBe("da-lat");
    expect(latestDraft.budgetDescription.replace(/\D/g, "")).toBe("7000000");
    expect(latestDraft.pace).toBe("relaxed");
    expect(latestDraft.transport).toBe("motorbike");
    expect(latestDraft.interests).toEqual(["cafe", "food"]);
    expect(latestDraft.adults).toBe(3);
  });

  it("calls PATCH /api/profile without user_id when save-profile-default-toggle is ON (AC 3)", async () => {
    const api = createPlansApi();
    const { navigation } = renderPlansList(api);

    fireEvent.press(await screen.findByTestId("plans-create-btn"));
    const budgetInput = await screen.findByDisplayValue(/4.?500.?000/);
    fireEvent.changeText(budgetInput, "6000000");

    const toggle = screen.getByTestId("save-profile-default-toggle");
    toggleSwitchOrCheckbox(toggle, true);

    fireEvent.press(screen.getByTestId("plan-create-dest-nha-trang"));
    fireEvent.press(screen.getByTestId("plan-create-confirm-btn"));

    await waitFor(() => expect(api.updateProfile).toHaveBeenCalledTimes(1));
    const patchArg = api.updateProfile.mock.calls[0][0];
    expect(patchArg.default_budget_vnd).toBe(6_000_000);
    expect(JSON.stringify(patchArg)).not.toContain("user_id");
    await waitFor(() => expect(navigation.navigate).toHaveBeenCalled());
  });

  it("blocks proceeding when getDestinations fails and reports updateProfile failure cleanly (AC 3 & Section 6)", async () => {
    const destFailApi = createPlansApi({
      getDestinations: jest
        .fn()
        .mockRejectedValue(new ApiClientError("unavailable", "Không tải được điểm đến", 503))
    });
    const { navigation: navFail } = renderPlansList(destFailApi);

    fireEvent.press(await screen.findByTestId("plans-create-btn"));
    expect(await screen.findByText(/Không tải được điểm đến/)).toBeTruthy();
    expect(screen.queryByTestId("plan-create-dest-da-lat")).toBeNull();
    expect(navFail.navigate).not.toHaveBeenCalled();

    const saveFailApi = createPlansApi({
      updateProfile: jest
        .fn()
        .mockRejectedValue(new ApiClientError("unavailable", "Lưu hồ sơ thất bại", 503))
    });
    const { navigation: navSaveFail } = renderPlansList(saveFailApi);
    fireEvent.press(await screen.findByTestId("plans-create-btn"));
    await screen.findByTestId("plan-create-dest-da-lat");
    toggleSwitchOrCheckbox(screen.getByTestId("save-profile-default-toggle"), true);
    fireEvent.press(screen.getByTestId("plan-create-dest-da-lat"));
    fireEvent.press(screen.getByTestId("plan-create-confirm-btn"));

    expect(await screen.findByText(/Lưu hồ sơ thất bại/)).toBeTruthy();
    expect(navSaveFail.navigate).not.toHaveBeenCalled();
  });

  it("auto-opens create modal with preselectedDestinationId when navigated from Khám phá (AC 4)", async () => {
    const api = createPlansApi();
    let latestDraft: TripDraft = emptyDraft;
    const { navigation } = renderPlansList(api, {
      routeParams: { openCreate: true, preselectedDestinationId: "nha-trang" },
      onDraftChange: (d) => {
        latestDraft = d;
      }
    });

    expect(await screen.findByTestId("plan-create-modal")).toBeTruthy();
    await screen.findByTestId("plan-create-dest-nha-trang");
    await screen.findByDisplayValue(/4.?500.?000/);

    fireEvent.press(screen.getByTestId("plan-create-confirm-btn"));

    await waitFor(() => expect(navigation.navigate).toHaveBeenCalled());
    expect(latestDraft.destination?.destination_id).toBe("nha-trang");
  });

  it("wires bottom-tab-plan on other tabs (e.g. ProfileScreen) to navigate to PlansList (AC 1)", async () => {
    const api = createFullApiMock(createPlansApi());
    const tabDispatch = jest.fn();
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn(), getParent: () => ({ dispatch: tabDispatch }) };

    render(
      <AuthProvider api={api}>
        <ProfileScreen
          navigation={navigation as never}
          route={{ key: "profile", name: "Profile" } as never}
        />
      </AuthProvider>
    );

    const planTab = await screen.findByTestId("bottom-tab-plan");
    fireEvent.press(planTab);

    expect(tabDispatch).toHaveBeenCalledWith(expect.objectContaining({ type: "JUMP_TO", payload: { name: "PlanTab" } }));
  });

  it("filters plans by destination, shows plans-filtered-empty-state when 0 match, and resets filter (AC 3)", async () => {
    const daLatOnlyTrips: TripResponse[] = [
      {
        ...sampleTrips[0],
        itinerary_confirmation: "confirmed"
      }
    ];
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: daLatOnlyTrips })
    });
    renderPlansList(api);

    await screen.findByTestId("plan-card-trip-dl-1");
    expect(screen.getByText("Đã xác nhận")).toBeTruthy();
    expect(screen.getByText(/Tạo ngày/)).toBeTruthy();

    fireEvent.press(screen.getByTestId("plans-filter-nha-trang"));
    expect(screen.getByTestId("plans-filtered-empty-state")).toBeTruthy();
    expect(screen.queryByTestId("plans-empty-state")).toBeNull();
    expect(screen.queryByTestId("plan-card-trip-dl-1")).toBeNull();

    fireEvent.press(screen.getByTestId("plans-filter-reset-btn"));
    expect(screen.getByTestId("plan-card-trip-dl-1")).toBeTruthy();
    expect(screen.queryByTestId("plans-filtered-empty-state")).toBeNull();
  });

  it("sorts plans by created_at newest/oldest and displays truthful draft confirmation badge (AC 3)", async () => {
    const mixedTrips: TripResponse[] = [
      {
        ...sampleTrips[0],
        created_at: "2026-11-10T08:00:00Z",
        itinerary_confirmation: "draft"
      },
      {
        ...sampleTrips[1],
        created_at: "2026-11-15T09:00:00Z",
        itinerary_confirmation: "confirmed"
      }
    ];
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: mixedTrips })
    });
    renderPlansList(api);

    await screen.findByTestId("plan-card-trip-dl-1");
    expect(screen.getByText("Bản nháp")).toBeTruthy();
    expect(screen.getByText("Đã xác nhận")).toBeTruthy();

    const cardsNewest = screen.getAllByTestId(/^plan-card-trip-/);
    expect(cardsNewest.map((el) => el.props.testID)).toEqual([
      "plan-card-trip-nt-2",
      "plan-card-trip-dl-1"
    ]);

    fireEvent.press(screen.getByTestId("plans-sort-oldest"));
    const cardsOldest = screen.getAllByTestId(/^plan-card-trip-/);
    expect(cardsOldest.map((el) => el.props.testID)).toEqual([
      "plan-card-trip-dl-1",
      "plan-card-trip-nt-2"
    ]);
  });

  it("deletes a plan via plans-list-delete-modal and removes it from the list without navigating (AC 3)", async () => {
    const deleteTrip = jest.fn().mockResolvedValue(undefined);
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      deleteTrip
    });
    const { navigation } = renderPlansList(api);

    await screen.findByTestId("plan-card-trip-dl-1");
    fireEvent.press(screen.getByTestId("plan-card-delete-trip-dl-1"));

    expect(screen.getByTestId("plans-list-delete-modal")).toBeTruthy();
    expect(navigation.navigate).not.toHaveBeenCalled();

    fireEvent.press(screen.getByTestId("plans-list-delete-cancel-btn"));
    expect(screen.queryByTestId("plans-list-delete-modal")).toBeNull();
    expect(deleteTrip).not.toHaveBeenCalled();

    fireEvent.press(screen.getByTestId("plan-card-delete-trip-dl-1"));
    fireEvent.press(screen.getByTestId("plans-list-delete-confirm-btn"));

    await waitFor(() => expect(deleteTrip).toHaveBeenCalledWith("trip-dl-1"));
    await waitFor(() => expect(screen.queryByTestId("plan-card-trip-dl-1")).toBeNull());
    expect(screen.getByTestId("plan-card-trip-nt-2")).toBeTruthy();
  });

  it("keeps the plan card and displays a safe error when deleteTrip fails with 503 (Single-Fault Isolation)", async () => {
    const deleteTrip = jest
      .fn()
      .mockRejectedValue(new ApiClientError("unavailable", "Dịch vụ tạm thời gián đoạn", 503));
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      deleteTrip
    });
    renderPlansList(api);

    await screen.findByTestId("plan-card-trip-dl-1");
    fireEvent.press(screen.getByTestId("plan-card-delete-trip-dl-1"));
    fireEvent.press(screen.getByTestId("plans-list-delete-confirm-btn"));

    await waitFor(() => expect(deleteTrip).toHaveBeenCalledWith("trip-dl-1"));
    expect(await screen.findByText(/Dịch vụ tạm thời gián đoạn/)).toBeTruthy();
    expect(screen.getByTestId("plan-card-trip-dl-1")).toBeTruthy();
  });
});
