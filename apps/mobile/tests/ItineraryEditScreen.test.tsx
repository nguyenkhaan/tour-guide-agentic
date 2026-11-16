import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { TripApi, TripProfileResponse, TripResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryEditScreen } from "../src/features/trip/ItineraryEditScreen";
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

function renderEdit({ tripApi, slotId = "slot-day1-1" }: { tripApi?: TripApi; slotId?: string } = {}) {
  const navigation = { goBack: jest.fn(), navigate: jest.fn(), replace: jest.fn() };
  const route = { key: "itinerary-edit", name: "ItineraryEdit" as const, params: slotId ? { tripId: "trip-1", slotId } : { tripId: "trip-1" } };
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
  it("edits a note and reloads the canonical itinerary after apply", async () => {
    const { api, navigation } = renderEdit();
    fireEvent.changeText(screen.getByLabelText("Ghi chú"), "Mang nước");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    await waitFor(() => expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", {
      kind: "note", expected_version: 3, slot_id: "slot-day1-1", note: "Mang nước"
    }));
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
    fireEvent.press(screen.getByText("Đổi giờ"));
    fireEvent.changeText(screen.getByLabelText("Giờ bắt đầu"), "18:00");
    fireEvent.changeText(screen.getByLabelText("Giờ kết thúc"), "19:00");
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    expect(await screen.findByText(/Ngoài giờ mở cửa/)).toBeTruthy();
    expect(api.getTrip).toHaveBeenCalledTimes(1);
  });

  it("uses explicit optimize mode and replaces the result with the new draft", async () => {
    const { api, navigation } = renderEdit({ slotId: "" });
    fireEvent.changeText(screen.getByLabelText("Ghi chú thêm"), "Ưu tiên điểm trong nhà");
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    await waitFor(() => expect(api.replanItinerary).toHaveBeenCalledWith("trip-1", {
      expected_version: 3, instruction: "Ưu tiên điểm trong nhà"
    }));
    expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" });
  });

  it("serializes form-style replan choices and keeps the note below them", async () => {
    const { api } = renderEdit({ slotId: "" });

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
      expect(api.replanItinerary).toHaveBeenCalledWith("trip-1", {
        expected_version: 3,
        preferences: ["weather_rain", "indoor", "relaxed", "reduce_travel"],
        instruction: "Cần nghỉ giữa các điểm"
      })
    );
  });

  it("requires a preference or note before submitting replan", async () => {
    const { api } = renderEdit({ slotId: "" });
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    expect(await screen.findByText("Hãy chọn ít nhất một ưu tiên hoặc nhập ghi chú."))
      .toBeTruthy();
    expect(api.replanItinerary).not.toHaveBeenCalled();
  });

  it("requires reload after a version conflict and never replays the write", async () => {
    const getTrip = jest.fn().mockResolvedValue({ trip_id: "trip-1", destination_id: "da-lat", version: 4, status: "planned", itinerary: fixture.itinerary, validation: fixture.validation } as TripResponse);
    const api = createTripApi({
      getTrip,
      patchItinerary: jest.fn().mockRejectedValue(new ApiClientError("conflict", "Trip version conflict", 409))
    });
    renderEdit({ tripApi: api });
    await waitFor(() => expect(getTrip).toHaveBeenCalledWith("trip-1"));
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
});
