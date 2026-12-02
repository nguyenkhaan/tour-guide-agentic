import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { TripApi, TripProfileResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { TripBasicScreen } from "../src/features/trip/screens/TripBasicScreen";
import { emptyDraft, TripDraftProvider, type TripDraft } from "../src/features/trip/TripDraftContext";
import { TripProfileSummaryScreen } from "../src/features/trip/screens/TripProfileSummaryScreen";
import { TripSuggestionsScreen } from "../src/features/trip/screens/TripSuggestionsScreen";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

const baseProfile: TripProfileResponse["profile"] = {
  destination_id: "da-lat",
  requested_destination: null,
  start_date: "2026-12-20",
  end_date: "2026-12-22",
  travelers: { adults: 2, children: [], mobility_notes: null },
  budget_vnd: { total: null, includes: [] },
  interests: ["cafe"],
  pace: "relaxed",
  transport: "motorbike",
  language: "vi",
  hard_constraints: [],
  missing_info: ["budget"],
  route: "ask_user"
};

const clarifying: TripProfileResponse = {
  trip_id: "trip-1",
  run_id: "run-1",
  agent_session_id: null,
  destination_id: "da-lat",
  title: null,
  status: "clarifying",
  version: 1,
  profile: baseProfile,
  clarification_questions: ["Tổng ngân sách dự kiến là bao nhiêu VND?"]
};

const ready: TripProfileResponse = {
  ...clarifying,
  status: "ready_for_plan",
  version: 2,
  profile: { ...baseProfile, budget_vnd: { total: 5_000_000, includes: [] }, missing_info: [], route: "plan" },
  clarification_questions: []
};

const draft: TripDraft = {
  ...emptyDraft,
  destination: mockDestinationCatalog[0],
  startDate: "20/12/2026",
  endDate: "22/12/2026",
  transport: "motorbike",
  pace: "relaxed",
  interests: ["cafe"]
};

function fakeTripApi(overrides: Partial<TripApi> = {}): TripApi {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn().mockResolvedValue(clarifying),
    updateTripProfile: jest.fn().mockResolvedValue(ready),
    createItinerary: jest.fn(),
    createTripSuggestions: jest.fn().mockResolvedValue({ trip_id: "trip-1", profile_version: 2, run_id: "run-suggestions", destination_id: "da-lat", status: "none", message: "Chưa có gợi ý phù hợp.", items: [] }),
    ...overrides
  };
}

function navigationMock() {
  return { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn(), canGoBack: jest.fn().mockReturnValue(true) };
}

function renderScreen(Screen: React.ComponentType<any>, tripApi: TripApi, initialDraft: TripDraft = draft) {
  const navigation = navigationMock();
  render(
    <AuthProvider tripApi={tripApi}>
      <TripDraftProvider initialDraft={initialDraft}>
        <Screen navigation={navigation} route={{ key: "k", name: "x" }} />
      </TripDraftProvider>
    </AuthProvider>
  );
  return navigation;
}

describe("trip wizard wired to the intake API", () => {
  it("returns to destination selection when TripBasic is the stack root", () => {
    const navigation = renderScreen(TripBasicScreen, fakeTripApi());
    navigation.canGoBack.mockReturnValue(false);

    fireEvent.press(screen.getByRole("button", { name: "Quay lại" }));

    expect(navigation.replace).toHaveBeenCalledWith("CreateTrip");
    expect(navigation.goBack).not.toHaveBeenCalled();
  });

  it("returns to the previous screen when TripBasic has navigation history", () => {
    const navigation = renderScreen(TripBasicScreen, fakeTripApi());

    fireEvent.press(screen.getByRole("button", { name: "Quay lại" }));

    expect(navigation.goBack).toHaveBeenCalledTimes(1);
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("skips TripSuggestions and routes directly to PlanGenerating when route === 'plan' and questions are empty", async () => {
    const api = fakeTripApi({ createTripProfile: jest.fn().mockResolvedValue(ready) });
    const navigation = renderScreen(TripBasicScreen, api);
    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));
    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("PlanGenerating"));
  });
  it("blocks submit until every child age is entered", () => {
    renderScreen(TripBasicScreen, fakeTripApi(), { ...draft, children: 1, childAges: [null] });
    const submitBtn = screen.getByRole("button", { name: "Tạo lịch trình với AI" });
    expect(submitBtn.props.accessibilityState.disabled).toBe(true);

    fireEvent.changeText(screen.getByLabelText("Tuổi trẻ em 1"), "6");

    expect(screen.getByRole("button", { name: "Tạo lịch trình với AI" }).props.accessibilityState.disabled).toBe(false);
  });

  it("creates the trip profile and opens clarification when the agent asks", async () => {
    const tripApi = fakeTripApi();
    const navigation = renderScreen(TripBasicScreen, tripApi);

    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));

    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("TripSuggestions"));
    expect(tripApi.createTripProfile).toHaveBeenCalledWith(expect.objectContaining({ destination_id: "da-lat" }));
  });

  it("shows server clarification questions and patches the answer", async () => {
    const tripApi = fakeTripApi();
    const navigation = renderScreen(TripSuggestionsScreen, tripApi, { ...draft, trip: clarifying });

    expect(screen.getByText("Tổng ngân sách dự kiến là bao nhiêu VND?")).toBeTruthy();
    fireEvent.changeText(screen.getByLabelText("Câu trả lời của bạn"), "5 triệu");
    fireEvent.press(screen.getByRole("button", { name: "Gửi câu trả lời" }));

    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("PlanGenerating"));
    expect(tripApi.updateTripProfile).toHaveBeenCalledWith("trip-1", {
      destination_id: "da-lat",
      expected_version: 1,
      request_text: "5 triệu"
    });
  });

  it("stays on clarification with the next questions when still clarifying", async () => {
    const next = { ...clarifying, version: 2, clarification_questions: ["Bạn dự định đi từ ngày nào đến ngày nào?"] };
    const tripApi = fakeTripApi({ updateTripProfile: jest.fn().mockResolvedValue(next) });
    const navigation = renderScreen(TripSuggestionsScreen, tripApi, { ...draft, trip: clarifying });

    fireEvent.changeText(screen.getByLabelText("Câu trả lời của bạn"), "chưa biết");
    fireEvent.press(screen.getByRole("button", { name: "Gửi câu trả lời" }));

    expect(await screen.findByText("Bạn dự định đi từ ngày nào đến ngày nào?")).toBeTruthy();
    expect(navigation.navigate).not.toHaveBeenCalled();
  });

  it("reuses the created trip when the wizard input is unchanged", async () => {
    const tripApi = fakeTripApi();
    const navigation = renderScreen(TripBasicScreen, tripApi);

    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));
    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledTimes(1));
    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));
    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledTimes(2));

    expect(tripApi.createTripProfile).toHaveBeenCalledTimes(1);
    expect(navigation.navigate).toHaveBeenLastCalledWith("TripSuggestions");
  });

  it("creates a new trip when the wizard input changed", async () => {
    const tripApi = fakeTripApi();
    const navigation = renderScreen(TripBasicScreen, tripApi);

    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));
    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledTimes(1));
    fireEvent.changeText(screen.getByLabelText("Ngân sách dự kiến"), "5 triệu");
    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));
    await waitFor(() => expect(navigation.navigate).toHaveBeenCalledTimes(2));

    expect(tripApi.createTripProfile).toHaveBeenCalledTimes(2);
  });

  it("keeps the form and shows retry when intake is unavailable", async () => {
    const tripApi = fakeTripApi({
      createTripProfile: jest.fn().mockRejectedValue(new ApiClientError("unavailable", "Không thể kết nối máy chủ"))
    });
    const navigation = renderScreen(TripBasicScreen, tripApi, { ...draft, budgetDescription: "8 triệu" });

    fireEvent.press(screen.getByRole("button", { name: "Tạo lịch trình với AI" }));

    expect(await screen.findByText("Chưa gửi được hồ sơ chuyến đi. Hãy thử lại.")).toBeTruthy();
    expect(screen.getByDisplayValue("8 triệu")).toBeTruthy();
    expect(navigation.navigate).not.toHaveBeenCalled();
  });

  it("summary shows the server profile and enables planning only when ready", () => {
    renderScreen(TripProfileSummaryScreen, fakeTripApi(), { ...draft, trip: ready });

    expect(screen.getByText("5.000.000 VND")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tạo lịch trình với AI" }).props.accessibilityState.disabled).toBe(false);
  });

  it("summary blocks planning for an unsupported or unfinished profile", () => {
    renderScreen(TripProfileSummaryScreen, fakeTripApi(), { ...draft, trip: clarifying });

    expect(screen.getByText("Chưa xác minh")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tạo lịch trình với AI" }).props.accessibilityState.disabled).toBe(true);
  });
});
