import React from "react";
import { StyleSheet, type StyleProp, type ViewStyle } from "react-native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type {
  DestinationCatalog,
  TourGuideApi,
  TripListResponse,
  TripProfileResponse,
  TripResponse,
  UserProfile
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ProfileScreen } from "../src/features/profile/screens/ProfileScreen";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import {
  PlansListScreen,
  type PlansListScreenProps
} from "../src/features/trip/screens/PlansListScreen";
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
    requestPasswordReset: jest.fn(),
    verifyPasswordReset: jest.fn(),
    confirmPasswordReset: jest.fn(),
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
    startNarrationRun: jest.fn(),
    getNarrationRun: jest.fn(),
    getProfile: plansApi.getProfile,
    updateProfile: plansApi.updateProfile,
    listAgentSessions: jest.fn(),
    getAgentSession: jest.fn(),
    createAgentSession: jest.fn(),
    updateAgentSession: jest.fn(),
    deleteAgentSession: jest.fn(),
    listSessionMessages: jest.fn(),
    createSessionMessage: jest.fn(),
    createAssistantChatSession: jest.fn(),
    sendAssistantChatMessage: jest.fn()
  };
}

function renderPlansList(
  api: jest.Mocked<PlansApi>,
  options: {
    routeParams?: RootStackParamList["PlansList"];
    onDraftChange?: (draft: TripDraft) => void;
    initialDraft?: TripDraft;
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
      <TripDraftProvider initialDraft={options.initialDraft ?? emptyDraft}>
        <DraftObserver />
        <PlansListScreen
          navigation={navigation as never}
          route={{
            key: "plans-list",
            name: "PlansList",
            params: options.routeParams
          } as never}
          apiOverride={api}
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
    expect(screen.getByText("Chưa có kế hoạch nào")).toBeTruthy();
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

    const daLatCard = await screen.findByTestId("plan-open-trip-dl-1");
    expect(screen.getByTestId("plan-card-trip-nt-2")).toBeTruthy();
    expect(screen.getByText(/Nghỉ dưỡng Đà Lạt 3N2Đ/)).toBeTruthy();
    expect(screen.getByText(/Biển Nha Trang cuối tuần/)).toBeTruthy();

    fireEvent.press(daLatCard);

    expect(navigation.navigate).toHaveBeenCalledWith("ItineraryResult", {
      tripId: "trip-dl-1"
    });
  });

  it("navigates directly to CreateTrip when plans-create-btn is pressed without rendering plan-create-modal", async () => {
    const api = createPlansApi();
    const { navigation } = renderPlansList(api);

    fireEvent.press(await screen.findByTestId("plans-create-btn"));

    expect(screen.queryByTestId("plan-create-modal")).toBeNull();
    expect(navigation.navigate).toHaveBeenCalledWith("CreateTrip");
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
    expect(screen.queryByText("Đã xác nhận")).toBeNull();
    expect(screen.getAllByText(/ngân sách chưa xác minh|₫/).length).toBeGreaterThan(0);

    fireEvent.press(screen.getByTestId("plans-filter-nha-trang"));
    expect(screen.getByTestId("plans-filtered-empty-state")).toBeTruthy();
    expect(screen.queryByTestId("plans-empty-state")).toBeNull();
    expect(screen.queryByTestId("plan-card-trip-dl-1")).toBeNull();

    fireEvent.press(screen.getByTestId("plans-filter-reset-btn"));
    expect(screen.getByTestId("plan-card-trip-dl-1")).toBeTruthy();
    expect(screen.queryByTestId("plans-filtered-empty-state")).toBeNull();
  });

  it("sorts plans by created_at newest/oldest and displays 'Nháp' badge only for drafts", async () => {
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
    expect(screen.getAllByText("Bản nháp")).toHaveLength(1);
    expect(screen.queryByText("Đã xác nhận")).toBeNull();

    const cardsNewest = screen.getAllByTestId(/^plan-card-trip-/);
    expect(cardsNewest.map((el) => el.props.testID)).toEqual([
      "plan-card-trip-nt-2",
      "plan-card-trip-dl-1"
    ]);

    fireEvent.press(screen.getByTestId("plans-sort-toggle"));
    const cardsOldest = screen.getAllByTestId(/^plan-card-trip-/);
    expect(cardsOldest.map((el) => el.props.testID)).toEqual([
      "plan-card-trip-dl-1",
      "plan-card-trip-nt-2"
    ]);
  });

  it("deletes selected plans via long-press selection mode + plans-list-delete-modal without navigating", async () => {
    const deleteTrip = jest.fn().mockResolvedValue(undefined);
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      deleteTrip
    });
    const { navigation } = renderPlansList(api);

    const card = await screen.findByTestId("plan-open-trip-dl-1");
    fireEvent(card, "longPress");
    fireEvent.press(screen.getByTestId("plans-bulk-delete-btn"));

    expect(screen.getByTestId("plans-list-delete-modal")).toBeTruthy();
    expect(navigation.navigate).not.toHaveBeenCalled();

    fireEvent.press(screen.getByTestId("plans-list-delete-cancel-btn"));
    expect(screen.queryByTestId("plans-list-delete-modal")).toBeNull();
    expect(deleteTrip).not.toHaveBeenCalled();

    fireEvent.press(screen.getByTestId("plans-bulk-delete-btn"));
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

    const card = await screen.findByTestId("plan-open-trip-dl-1");
    fireEvent(card, "longPress");
    fireEvent.press(screen.getByTestId("plans-bulk-delete-btn"));
    fireEvent.press(screen.getByTestId("plans-list-delete-confirm-btn"));

    await waitFor(() => expect(deleteTrip).toHaveBeenCalledWith("trip-dl-1"));
    expect(await screen.findByText(/Không thể xóa một số kế hoạch/)).toBeTruthy();
    expect(screen.getByTestId("plan-card-trip-dl-1")).toBeTruthy();
  });

  it("edits a plan title inline via pencil -> input + save icon without navigating", async () => {
    const updateTripTitle = jest.fn().mockResolvedValue({
      ...sampleTrips[0],
      title: "Đà Lạt mùa hoa",
      version: 4
    });
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      updateTripTitle
    });
    const { navigation } = renderPlansList(api);

    const editBtn = await screen.findByTestId("plan-title-edit-btn-trip-dl-1");
    expect(within(screen.getByTestId("plan-open-trip-dl-1")).queryByTestId("plan-title-edit-btn-trip-dl-1")).toBeNull();
    fireEvent.press(editBtn, { stopPropagation: jest.fn() });

    expect(navigation.navigate).not.toHaveBeenCalled();
    const input = screen.getByTestId("plan-title-input-trip-dl-1");
    expect(within(screen.getByTestId("plan-open-trip-dl-1")).queryByTestId("plan-title-save-btn-trip-dl-1")).toBeNull();
    expect(input.props.value).toBe("Nghỉ dưỡng Đà Lạt 3N2Đ");

    fireEvent.changeText(input, "  Đà Lạt mùa hoa  ");
    fireEvent.press(screen.getByTestId("plan-title-save-btn-trip-dl-1"), { stopPropagation: jest.fn() });

    await waitFor(() =>
      expect(updateTripTitle).toHaveBeenCalledWith("trip-dl-1", {
        expected_version: 3,
        title: "Đà Lạt mùa hoa"
      })
    );
    expect(await screen.findByText("Đà Lạt mùa hoa")).toBeTruthy();
    expect(screen.queryByTestId("plan-title-input-trip-dl-1")).toBeNull();
    expect(screen.getByTestId("plan-title-edit-btn-trip-dl-1")).toBeTruthy();
    expect(navigation.navigate).not.toHaveBeenCalled();
  });

  it("keeps edit mode open and displays inline error on blank title or 409 conflict", async () => {
    const updateTripTitle = jest
      .fn()
      .mockRejectedValue(new ApiClientError("conflict", "Trip state has changed", 409));
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      updateTripTitle
    });
    renderPlansList(api);

    fireEvent.press(await screen.findByTestId("plan-title-edit-btn-trip-dl-1"), {
      stopPropagation: jest.fn()
    });
    const input = screen.getByTestId("plan-title-input-trip-dl-1");

    fireEvent.changeText(input, "   ");
    fireEvent.press(screen.getByTestId("plan-title-save-btn-trip-dl-1"), { stopPropagation: jest.fn() });
    expect(await screen.findByText(/không được để trống/i)).toBeTruthy();
    expect(updateTripTitle).not.toHaveBeenCalled();
    expect(screen.getByTestId("plan-title-input-trip-dl-1")).toBeTruthy();

    fireEvent.changeText(screen.getByTestId("plan-title-input-trip-dl-1"), "Đà Lạt mới");
    fireEvent.press(screen.getByTestId("plan-title-save-btn-trip-dl-1"), { stopPropagation: jest.fn() });

    await waitFor(() => expect(updateTripTitle).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Kế hoạch vừa thay đổi/)).toBeTruthy();
    expect(screen.getByTestId("plan-title-input-trip-dl-1").props.value).toBe("Đà Lạt mới");
  });

  it("submits via keyboard, syncs matching draft.trip, and enforces >=44x44 touch targets and accessibility labels", async () => {
    const assertTouchTarget = (element: {
      props: { style?: StyleProp<ViewStyle>; hitSlop?: unknown; accessibilityRole?: unknown };
    }) => {
      expect(element.props.accessibilityRole).toBe("button");
      const flat = StyleSheet.flatten(element.props.style) as
        | { width?: number; minWidth?: number; height?: number; minHeight?: number }
        | undefined;
      const rawHitSlop = element.props.hitSlop;
      const hit =
        typeof rawHitSlop === "number"
          ? { top: rawHitSlop, bottom: rawHitSlop, left: rawHitSlop, right: rawHitSlop }
          : (rawHitSlop as { top?: number; bottom?: number; left?: number; right?: number } | undefined);
      const effW = Math.max(flat?.minWidth ?? 0, flat?.width ?? 0) + (hit?.left ?? 0) + (hit?.right ?? 0);
      const effH = Math.max(flat?.minHeight ?? 0, flat?.height ?? 0) + (hit?.top ?? 0) + (hit?.bottom ?? 0);
      expect(effW).toBeGreaterThanOrEqual(44);
      expect(effH).toBeGreaterThanOrEqual(44);
    };

    const updateTripTitle = jest.fn().mockResolvedValue({
      ...sampleTrips[0],
      title: "Đà Lạt sương sớm",
      version: 4
    });
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      updateTripTitle
    });
    let latestDraft: TripDraft = emptyDraft;
    renderPlansList(api, {
      initialDraft: {
        ...emptyDraft,
        trip: {
          trip_id: "trip-dl-1",
          version: 3,
          destination_id: "da-lat",
          status: "planned",
          title: "Nghỉ dưỡng Đà Lạt 3N2Đ"
        } as TripProfileResponse
      },
      onDraftChange: (d) => {
        latestDraft = d;
      }
    });

    const editBtn = await screen.findByTestId("plan-title-edit-btn-trip-dl-1");
    expect(editBtn.props.accessibilityLabel).toBe("Đổi tên kế hoạch Nghỉ dưỡng Đà Lạt 3N2Đ");
    assertTouchTarget(editBtn);

    fireEvent.press(editBtn, { stopPropagation: jest.fn() });
    const input = screen.getByTestId("plan-title-input-trip-dl-1");
    const saveBtn = screen.getByTestId("plan-title-save-btn-trip-dl-1");
    expect(saveBtn.props.accessibilityLabel).toBe("Lưu tên kế hoạch");
    assertTouchTarget(saveBtn);

    fireEvent.changeText(input, "Đà Lạt sương sớm");
    fireEvent(input, "submitEditing");

    await waitFor(() =>
      expect(updateTripTitle).toHaveBeenCalledWith("trip-dl-1", {
        expected_version: 3,
        title: "Đà Lạt sương sớm"
      })
    );
    expect(await screen.findByText("Đà Lạt sương sớm")).toBeTruthy();
    expect(latestDraft.trip?.title).toBe("Đà Lạt sương sớm");
    expect(latestDraft.trip?.version).toBe(4);
  });

  it("hides inline edit pencil button while in multi-select mode", async () => {
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips })
    });
    renderPlansList(api);

    const card = await screen.findByTestId("plan-open-trip-dl-1");
    expect(screen.getByTestId("plan-title-edit-btn-trip-dl-1")).toBeTruthy();

    fireEvent(card, "longPress");
    expect(screen.queryByTestId("plan-title-edit-btn-trip-dl-1")).toBeNull();
  });

  it("keeps edit mode open on 503 unavailable error (Single-Fault Isolation)", async () => {
    const updateTripTitle = jest
      .fn()
      .mockRejectedValue(new ApiClientError("unavailable", "Dịch vụ tạm thời gián đoạn", 503));
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      updateTripTitle
    });
    renderPlansList(api);

    fireEvent.press(await screen.findByTestId("plan-title-edit-btn-trip-dl-1"), {
      stopPropagation: jest.fn()
    });
    fireEvent.changeText(screen.getByTestId("plan-title-input-trip-dl-1"), "Đà Lạt bình yên");
    fireEvent.press(screen.getByTestId("plan-title-save-btn-trip-dl-1"), {
      stopPropagation: jest.fn()
    });

    await waitFor(() => expect(updateTripTitle).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Chưa lưu được tên kế hoạch/)).toBeTruthy();
    expect(screen.getByTestId("plan-title-input-trip-dl-1").props.value).toBe("Đà Lạt bình yên");
  });

  it("keeps edit mode open on 422 validation error (Single-Fault Isolation)", async () => {
    const updateTripTitle = jest
      .fn()
      .mockRejectedValue(new ApiClientError("validation_error", "Tên kế hoạch không hợp lệ", 422));
    const api = createPlansApi({
      listTrips: jest.fn().mockResolvedValue({ items: sampleTrips }),
      updateTripTitle
    });
    renderPlansList(api);

    fireEvent.press(await screen.findByTestId("plan-title-edit-btn-trip-dl-1"), {
      stopPropagation: jest.fn()
    });
    fireEvent.changeText(screen.getByTestId("plan-title-input-trip-dl-1"), "Tên bị từ chối");
    fireEvent.press(screen.getByTestId("plan-title-save-btn-trip-dl-1"), {
      stopPropagation: jest.fn()
    });

    await waitFor(() => expect(updateTripTitle).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Tên kế hoạch không hợp lệ/)).toBeTruthy();
    expect(screen.getByTestId("plan-title-input-trip-dl-1").props.value).toBe("Tên bị từ chối");
  });
});

describe("PlansListScreen lazy loading", () => {
  it("loads the first page only, then fetches the next page with the cursor when scrolled to the end", async () => {
    const firstPage = Array.from({ length: 10 }, (_, index) => ({ ...sampleTrips[0], trip_id: `trip-${index}`, title: `Chuyến ${index}` }));
    const listTrips = jest.fn()
      .mockResolvedValueOnce({ items: firstPage, next_cursor: "cursor-1" })
      .mockResolvedValueOnce({ items: [{ ...sampleTrips[0], trip_id: "trip-10", title: "Chuyến 10" }], next_cursor: null });
    renderPlansList(createPlansApi({ listTrips }));

    await waitFor(() => expect(listTrips).toHaveBeenCalledWith({ limit: 10 }));
    fireEvent(await screen.findByTestId("plans-flat-list"), "onEndReached");

    await waitFor(() => expect(listTrips).toHaveBeenCalledWith({ limit: 10, cursor: "cursor-1" }));
    expect(listTrips).toHaveBeenCalledTimes(2);
  });
});
