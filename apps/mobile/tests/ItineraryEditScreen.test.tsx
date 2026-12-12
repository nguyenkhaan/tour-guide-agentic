import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type {
  DestinationPoiCatalog,
  TripApi,
  TripProfileResponse,
  TripResponse
} from "../src/api/client/tourGuideApi";
import type { RootStackParamList } from "../src/navigation/types";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryEditScreen } from "../src/features/trip/screens/ItineraryEditScreen";
import { emptyDraft, TripDraftProvider } from "../src/features/trip/TripDraftContext";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";

const fixture = getItineraryFixture("valid", "da-lat");
const tripItinerary = { ...fixture, trip_id: "trip-1", version: 3 };

function createTripApi(overrides: Partial<TripApi> = {}): TripApi {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createItinerary: jest.fn(),
    getTrip: jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      version: 3,
      status: "planned",
      itinerary: tripItinerary.itinerary,
      validation: tripItinerary.validation
    } as TripResponse),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    patchItinerary: jest.fn().mockResolvedValue({
      applied: true,
      candidate: tripItinerary.itinerary,
      validation: tripItinerary.validation,
      version: 4
    }),
    replanItinerary: jest.fn().mockResolvedValue(fixture),
    ...overrides
  };
}

const samplePoiCatalog: DestinationPoiCatalog = {
  destination_id: "da-lat",
  bounds: { north: 12.1, south: 11.65, east: 108.55, west: 108.2 },
  items: [
    {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Thác Datanla",
      name_en: "Datanla Waterfall",
      category: "sightseeing",
      lat: 11.9028,
      lon: 108.4489,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 120000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 90,
      tags: ["waterfall"],
      source_url: "https://example.org/datanla",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    },
    {
      poi_id: "da-lat:poi:002",
      destination_id: "da-lat",
      name_vi: "Ga Đà Lạt",
      name_en: "Da Lat Railway Station",
      category: "culture",
      lat: 11.9417,
      lon: 108.4549,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 50000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 60,
      tags: ["heritage", "train"],
      source_url: "https://example.org/ga-da-lat",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    },
    {
      poi_id: "da-lat:poi:005",
      destination_id: "da-lat",
      name_vi: "Vườn hoa Đà Lạt",
      name_en: "Da Lat Flower Gardens",
      category: "nature",
      lat: 11.9482,
      lon: 108.4487,
      opening_hours: "Mo-Su 07:00-18:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 100000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 75,
      tags: ["flowers", "park"],
      source_url: "https://example.org/flower-garden",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    }
  ]
};

function renderEdit({
  tripApi,
  slotId = "slot-day1-1",
  routeParams
}: {
  tripApi?: TripApi;
  slotId?: string;
  routeParams?: Partial<RootStackParamList["ItineraryEdit"]>;
} = {}) {
  const navigation = { goBack: jest.fn(), navigate: jest.fn(), replace: jest.fn() };
  const params: RootStackParamList["ItineraryEdit"] = {
    tripId: "trip-1",
    ...(slotId ? { slotId } : {}),
    ...routeParams
  };
  const route = { key: "itinerary-edit", name: "ItineraryEdit" as const, params };
  const api = tripApi ?? createTripApi();
  const initialDraft = {
    ...emptyDraft,
    trip: { trip_id: "trip-1", destination_id: "da-lat", version: 3, status: "planned" } as TripProfileResponse,
    itinerary: tripItinerary
  };
  render(
    <AuthProvider tripApi={api}>
      <TripDraftProvider initialDraft={initialDraft}>
        <ItineraryEditScreen navigation={navigation as never} route={route as never} />
      </TripDraftProvider>
    </AuthProvider>
  );
  return { api, navigation };
}

describe("ItineraryEditScreen", () => {
  it("edits a stop atomically via update_slot and reloads the canonical itinerary after apply", async () => {
    const { api, navigation } = renderEdit();
    fireEvent.changeText(screen.getByTestId("edit-note-input"), "Mang nước");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    await waitFor(() => expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", expect.objectContaining({
      kind: "update_slot", expected_version: 3, slot_id: "slot-day1-1", note: "Mang nước"
    })));
    await waitFor(() => expect(api.getTrip).toHaveBeenCalledWith("trip-1"));
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
  });

  it("shows validator findings and does not reload when candidate is invalid", async () => {
    const api = createTripApi({
      patchItinerary: jest.fn().mockResolvedValue({
        applied: false,
        candidate: tripItinerary.itinerary,
        validation: {
          ...tripItinerary.validation,
          is_valid: false,
          status: "invalid",
          violations: [{ rule: "outside_opening_hours", severity: "error", slot_ref: "d1-s1", message: "Ngoài giờ mở cửa", suggestion: "Chọn khung giờ khác" }]
        },
        version: 3
      })
    });
    renderEdit({ tripApi: api });
    await waitFor(() => expect(api.getTrip).toHaveBeenCalledWith("trip-1"));
    fireEvent.changeText(screen.getByTestId("edit-start-time-input"), "18:00");
    fireEvent.changeText(screen.getByTestId("edit-end-time-input"), "19:00");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    expect(await screen.findByText(/Ngoài giờ mở cửa/)).toBeTruthy();
    expect(api.getTrip).toHaveBeenCalledTimes(1);
  });

  it("navigates to PlanGenerating in replan mode when optimize is submitted", async () => {
    const { api, navigation } = renderEdit({ slotId: "" });
    fireEvent.changeText(screen.getByLabelText("Ghi chú thêm"), "Ưu tiên điểm trong nhà");
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("PlanGenerating", {
      mode: "replan",
      tripId: "trip-1",
      replanRequest: { expected_version: 3, instruction: "Ưu tiên điểm trong nhà" }
    }));
    expect(api.replanItinerary).not.toHaveBeenCalled();
  });

  it("serializes form-style replan choices and keeps the note below them", async () => {
    const { navigation } = renderEdit({ slotId: "" });

    expect(screen.getByText("Thời tiết")).toBeTruthy();
    expect(screen.getByText("Không gian")).toBeTruthy();
    expect(screen.getByText("Nhịp độ")).toBeTruthy();
    expect(screen.getByText("Di chuyển")).toBeTruthy();
    fireEvent.press(screen.getByText("Mưa"));
    fireEvent.press(screen.getByText("Ưu tiên trong nhà"));
    fireEvent.press(screen.getByText("Thong thả"));
    fireEvent.press(screen.getByText("Giảm di chuyển"));
    fireEvent.changeText(screen.getByLabelText("Ghi chú thêm"), "Cần nghỉ giữa các điểm");
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    await waitFor(() =>
      expect(navigation.navigate).toHaveBeenCalledWith("PlanGenerating", {
        mode: "replan",
        tripId: "trip-1",
        replanRequest: {
          expected_version: 3,
          preferences: ["weather_rain", "indoor", "relaxed", "reduce_travel"],
          instruction: "Cần nghỉ giữa các điểm"
        }
      })
    );
  });

  it("requires a preference or note before submitting replan", async () => {
    const { api, navigation } = renderEdit({ slotId: "" });
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    expect(await screen.findByText("Hãy chọn ít nhất một ưu tiên hoặc nhập ghi chú."))
      .toBeTruthy();
    expect(api.replanItinerary).not.toHaveBeenCalled();
    expect(navigation.navigate).not.toHaveBeenCalled();
  });

  it("requires reload after a version conflict and never replays the write", async () => {
    const getTrip = jest.fn().mockResolvedValue({ trip_id: "trip-1", destination_id: "da-lat", version: 4, status: "planned", itinerary: fixture.itinerary, validation: fixture.validation } as TripResponse);
    const api = createTripApi({
      getTrip,
      patchItinerary: jest.fn().mockRejectedValue(new ApiClientError("conflict", "Trip version conflict", 409))
    });
    renderEdit({ tripApi: api });
    await waitFor(() => expect(getTrip).toHaveBeenCalledWith("trip-1"));
    fireEvent.changeText(screen.getByTestId("edit-note-input"), "Thay đổi thử");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    expect(await screen.findByTestId("reload-itinerary-after-conflict")).toBeTruthy();
    expect(getTrip).toHaveBeenCalledTimes(1);
    fireEvent.press(screen.getByTestId("reload-itinerary-after-conflict"));
    await waitFor(() => expect(getTrip).toHaveBeenCalledWith("trip-1"));
    expect(api.patchItinerary).toHaveBeenCalledTimes(1);
  });

  it("disables a completed slot and explains why it cannot be edited", async () => {
    const api = createTripApi({
      getTrip: jest.fn().mockResolvedValue({
        trip_id: "trip-1",
        destination_id: "da-lat",
        version: 3,
        status: "in_progress",
        completed_slot_ids: ["slot-day1-1"],
        itinerary: tripItinerary.itinerary,
        validation: tripItinerary.validation
      } as TripResponse)
    });
    renderEdit({ tripApi: api });

    expect(await screen.findByText(/đã hoàn tất nên không thể chỉnh sửa/)).toBeTruthy();
    expect(screen.queryByTestId("apply-itinerary-edit")).toBeNull();
  });

  it("allows picking any day/slot when opened from plan header without slotId", async () => {
    const { api, navigation } = renderEdit({
      slotId: "",
      routeParams: { dayNumber: 1, initialMode: "note" }
    });

    const day2Slots = tripItinerary.itinerary.days[1].slots;
    fireEvent.press(screen.getByTestId("edit-day-chip-2"));
    fireEvent.press(screen.getByTestId(`edit-slot-picker-${day2Slots[0].slot_id}`));
    fireEvent.changeText(screen.getByTestId("edit-note-input"), "Mang áo khoác");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    await waitFor(() =>
      expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", expect.objectContaining({
        kind: "update_slot",
        expected_version: 3,
        slot_id: day2Slots[0].slot_id,
        note: "Mang áo khoác"
      }))
    );
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
  });

  it("opens Area POI Catalog, searches/filters destination POIs, updates Section 1 locally and saves on apply", async () => {
    const api = createTripApi({
      getDestinationPois: jest.fn().mockResolvedValue(samplePoiCatalog)
    });
    const firstSlotId = tripItinerary.itinerary.days[0].slots[0].slot_id;
    const { navigation } = renderEdit({
      slotId: firstSlotId,
      routeParams: { initialMode: "replace_poi" },
      tripApi: api
    });

    fireEvent.press(await screen.findByTestId("edit-stop-info-card"));
    expect(screen.getByTestId("area-poi-catalog-screen")).toBeTruthy();
    expect(await screen.findByTestId("area-poi-item-da-lat:poi:002")).toBeTruthy();
    expect(screen.getByTestId("area-poi-item-da-lat:poi:005")).toBeTruthy();

    fireEvent.changeText(screen.getByTestId("area-poi-search-input"), "Vườn hoa");
    expect(screen.queryByTestId("area-poi-item-da-lat:poi:002")).toBeNull();
    expect(screen.getByTestId("area-poi-item-da-lat:poi:005")).toBeTruthy();

    fireEvent.press(screen.getByTestId("select-and-save-poi-da-lat:poi:005"));
    expect(api.patchItinerary).not.toHaveBeenCalled();

    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    await waitFor(() =>
      expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", expect.objectContaining({
        kind: "update_slot",
        expected_version: 3,
        slot_id: firstSlotId,
        poi_id: "da-lat:poi:005"
      }))
    );
    await waitFor(() => expect(api.getTrip).toHaveBeenCalledWith("trip-1"));
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
  });

  it("auto-opens Area POI Catalog when openPoiPicker is true and supports add_slot and remove_slot", async () => {
    const api = createTripApi({
      getDestinationPois: jest.fn().mockResolvedValue(samplePoiCatalog)
    });
    renderEdit({
      slotId: "",
      routeParams: { dayNumber: 2, initialMode: "add_slot", openPoiPicker: true },
      tripApi: api
    });

    expect(await screen.findByTestId("area-poi-catalog-screen")).toBeTruthy();
    fireEvent.press(await screen.findByTestId("select-and-save-poi-da-lat:poi:002"));

    expect(screen.queryByTestId("area-poi-catalog-screen")).toBeNull();
    fireEvent.changeText(screen.getByTestId("edit-start-time-input"), "15:00");
    fireEvent.changeText(screen.getByTestId("edit-end-time-input"), "16:30");
    fireEvent.changeText(screen.getByTestId("edit-note-input"), "Chụp ảnh");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    await waitFor(() =>
      expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", {
        kind: "add_slot",
        expected_version: 3,
        day_number: 2,
        poi_id: "da-lat:poi:002",
        start_time: "15:00",
        end_time: "16:30",
        note: "Chụp ảnh"
      })
    );

    const slotId = tripItinerary.itinerary.days[0].slots[0].slot_id;
    renderEdit({ slotId, tripApi: api });
    fireEvent.press(screen.getByTestId("remove-slot-button"));

    await waitFor(() =>
      expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", {
        kind: "remove_slot",
        expected_version: 3,
        slot_id: slotId
      })
    );
  });

  it("serializes target_days when selected on AI replan", async () => {
    const { navigation } = renderEdit({ slotId: "" });

    fireEvent.press(screen.getByTestId("replan-target-day-2"));
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    await waitFor(() =>
      expect(navigation.navigate).toHaveBeenCalledWith("PlanGenerating", {
        mode: "replan",
        tripId: "trip-1",
        replanRequest: {
          expected_version: 3,
          target_days: [2]
        }
      })
    );
  });

  it("keeps screen open and surfaces validator violations when save returns applied=false", async () => {
    const api = createTripApi({
      getDestinationPois: jest.fn().mockResolvedValue(samplePoiCatalog),
      patchItinerary: jest.fn().mockResolvedValue({
        applied: false,
        candidate: tripItinerary.itinerary,
        validation: {
          ...tripItinerary.validation,
          is_valid: false,
          status: "invalid",
          violations: [
            {
              rule: "outside_opening_hours",
              severity: "error",
              slot_ref: "slot-day1-1",
              message: "Điểm mới đóng cửa trong khung giờ này",
              suggestion: "Chọn địa điểm khác"
            }
          ]
        },
        version: 3
      })
    });
    const firstSlotId = tripItinerary.itinerary.days[0].slots[0].slot_id;
    const { navigation } = renderEdit({
      slotId: firstSlotId,
      routeParams: { initialMode: "replace_poi", openPoiPicker: true },
      tripApi: api
    });

    fireEvent.press(await screen.findByTestId("select-and-save-poi-da-lat:poi:005"));
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    expect(await screen.findByText(/Ngoài giờ mở cửa/)).toBeTruthy();
    expect(screen.queryByText(/Điểm mới đóng cửa trong khung giờ này/)).toBeNull();
    expect(navigation.goBack).not.toHaveBeenCalled();
  });

  it("degrades cleanly when AreaPoiCatalog fails to load destination POIs", async () => {
    const api = createTripApi({
      getDestinationPois: jest
        .fn()
        .mockRejectedValue(new ApiClientError("unavailable", "Không tải được danh sách địa điểm", 503))
    });
    renderEdit({
      slotId: tripItinerary.itinerary.days[0].slots[0].slot_id,
      routeParams: { initialMode: "replace_poi", openPoiPicker: true },
      tripApi: api
    });

    expect(await screen.findByTestId("area-poi-catalog-screen")).toBeTruthy();
    expect(await screen.findByText(/Không thể tải danh sách địa điểm/)).toBeTruthy();
  });

  it("validates start/end time format and range inline and blocks saving invalid times", () => {
    const firstSlotId = tripItinerary.itinerary.days[0].slots[0].slot_id;
    renderEdit({ slotId: firstSlotId });

    fireEvent.changeText(screen.getByTestId("edit-start-time-input"), "25:99");
    expect(screen.getByTestId("edit-time-validation-error")).toHaveTextContent("Giờ bắt đầu phải có dạng HH:MM (00:00 – 23:59).");
    expect(screen.getByTestId("apply-itinerary-edit")).toBeDisabled();

    fireEvent.changeText(screen.getByTestId("edit-start-time-input"), "14:00");
    fireEvent.changeText(screen.getByTestId("edit-end-time-input"), "13:00");
    expect(screen.getByTestId("edit-time-validation-error")).toHaveTextContent("Giờ kết thúc phải sau giờ bắt đầu.");
    expect(screen.getByTestId("apply-itinerary-edit")).toBeDisabled();

    fireEvent.changeText(screen.getByTestId("edit-end-time-input"), "15:30");
    expect(screen.queryByTestId("edit-time-validation-error")).toBeNull();
    expect(screen.getByTestId("apply-itinerary-edit")).toBeEnabled();
  });
});
