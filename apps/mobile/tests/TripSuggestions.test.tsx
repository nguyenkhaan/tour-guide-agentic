import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { StrictMode, type ComponentProps } from "react";
import { ApiClientError } from "../src/api/client/errors";
import type { TripApi, TripProfileResponse, TripSuggestionsResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { emptyDraft, TripDraftProvider } from "../src/features/trip/TripDraftContext";
import { TripSuggestionsScreen } from "../src/features/trip/TripSuggestionsScreen";

const trip: TripProfileResponse = {
  trip_id: "synthetic-trip", run_id: "synthetic-run", version: 2, destination_id: "da-lat", status: "ready_for_plan",
  profile: { route: "plan", language: "vi", destination_id: "da-lat", start_date: "2026-12-20", end_date: "2026-12-22", travelers: { adults: 2, children: [] }, budget_vnd: { total: 5000000 }, interests: ["nature"] },
  clarification_questions: []
};
const available: TripSuggestionsResponse = {
  trip_id: trip.trip_id, run_id: "synthetic-suggestions-run", profile_version: 2, destination_id: "da-lat", status: "available", message: "Các địa điểm phù hợp từ dữ liệu đã duyệt.",
  items: [{ poi_id: "da-lat:poi:004", name: "Hồ Tuyền Lâm", reason: "Phù hợp sở thích thiên nhiên.", source_url: "https://example.org/synthetic-source" }]
};
function makeApi(): jest.Mocked<TripApi & Required<Pick<TripApi, "createTripSuggestions">>> {
  return { getDestinations: jest.fn(), createTripProfile: jest.fn(), updateTripProfile: jest.fn(), createItinerary: jest.fn(), createTripSuggestions: jest.fn().mockResolvedValue(available) };
}

it("sends only one suggestions request during StrictMode effect replay", async () => {
  const api = makeApi();
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), getParent: jest.fn(() => ({ dispatch: jest.fn() })) };
  const props = { navigation, route: {} } as unknown as ComponentProps<typeof TripSuggestionsScreen>;
  render(<StrictMode><AuthProvider tripApi={api}><TripDraftProvider initialDraft={{ ...emptyDraft, trip }}><TripSuggestionsScreen {...props} /></TripDraftProvider></AuthProvider></StrictMode>);
  await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" });
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(1);
});
function mount(api: TripApi, currentTrip = trip) {
  const listeners = new Map<string, () => void>();
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), getParent: jest.fn(() => ({ dispatch: jest.fn() })), addListener: jest.fn((event: string, listener: () => void) => { listeners.set(event, listener); return () => { listeners.delete(event); }; }) };
  const props = { navigation, route: {} } as unknown as ComponentProps<typeof TripSuggestionsScreen>;
  const tree = (show: boolean) => <AuthProvider tripApi={api}><TripDraftProvider initialDraft={{ ...emptyDraft, trip: currentTrip }}>{show ? <TripSuggestionsScreen {...props} /> : null}</TripDraftProvider></AuthProvider>;
  const view = render(tree(true));
  return { navigation, hide: () => view.rerender(tree(false)), show: () => view.rerender(tree(true)), focus: () => act(() => { listeners.get("focus")?.(); }) };
}
it("requests real suggestions using the current trip version and renders API names, reasons and source", async () => {
  const api = makeApi(); mount(api);
  await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" });
  expect(api.createTripSuggestions).toHaveBeenCalledWith(trip.trip_id, 2, expect.any(AbortSignal));
  expect(screen.getByText("Phù hợp sở thích thiên nhiên.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Nguồn: Hồ Tuyền Lâm" })).toBeTruthy();
});
it("asks at most three clarification questions and does not request POIs for an incomplete profile", () => {
  const api = makeApi();
  mount(api, { ...trip, status: "clarifying", profile: { ...trip.profile, route: "ask_user", missing_info: ["budget"] }, clarification_questions: ["Câu 1", "Câu 2", "Câu 3", "Câu 4"] });
  expect(screen.getByText("Câu 3")).toBeTruthy();
  expect(screen.queryByText("Câu 4")).toBeNull();
  expect(api.createTripSuggestions).not.toHaveBeenCalled();
  expect(screen.queryByText("Xem hồ sơ chuyến đi")).toBeNull();
});
it.each(["none", "needs_clarification", "temporarily_unavailable", "unsupported"] as const)("renders %s from the API without fabricating questions or POIs", async (status) => {
  const api = makeApi();
  api.createTripSuggestions.mockResolvedValue({ ...available, status, items: [], message: `Thông báo ${status}` });
  mount(api);
  if (status === "unsupported") await screen.findByText("Điểm đến chưa được hỗ trợ");
  else await screen.findByText(`Thông báo ${status}`);
  expect(screen.queryByRole("checkbox")).toBeNull();
  if (status === "temporarily_unavailable" || status === "unsupported") expect(screen.queryByText("Xem hồ sơ chuyến đi")).toBeNull();
});
it("preserves the typed answer across a network failure and retry", async () => {
  const api = makeApi();
  api.createTripSuggestions.mockRejectedValueOnce(new ApiClientError("unavailable", "Synthetic timeout"));
  mount(api);
  fireEvent.changeText(screen.getByLabelText("Câu trả lời của bạn"), "Ưu tiên ít di chuyển");
  fireEvent.press(await screen.findByText("Thử lại"));
  await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" });
  expect(screen.getByDisplayValue("Ưu tiên ít di chuyển")).toBeTruthy();
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(2);
});
it.each(["conflict", "unauthorized"] as const)("does not retry blindly after %s", async (kind) => {
  const api = makeApi(); api.createTripSuggestions.mockRejectedValue(new ApiClientError(kind, "sensitive internal response"));
  mount(api);
  await screen.findByText("Chưa tải được gợi ý");
  expect(screen.queryByText("Thử lại")).toBeNull();
  expect(screen.queryByText("sensitive internal response")).toBeNull();
  if (kind === "conflict") expect(screen.getByRole("button", { name: "Xem hồ sơ chuyến đi" }).props.accessibilityState.disabled).toBe(true);
});
it("saves POI choices and opens the summary without requesting suggestions for the new version", async () => {
  const api = makeApi();
  api.updateTripProfile.mockResolvedValue({ ...trip, version: 3 });
  api.createTripSuggestions.mockResolvedValueOnce(available).mockResolvedValue({ ...available, profile_version: 3 });
  const { navigation } = mount(api);
  fireEvent.press(await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" }));
  expect(screen.getByRole("button", { name: "Xem hồ sơ chuyến đi" }).props.accessibilityState.disabled).toBe(true);
  fireEvent.press(screen.getByText("Lưu lựa chọn và mong muốn"));
  await waitFor(() => expect(navigation.navigate).toHaveBeenCalledWith("TripProfileSummary"));
  expect(api.updateTripProfile).toHaveBeenCalledWith(trip.trip_id, expect.objectContaining({ expected_version: 2, request_text: expect.stringContaining("Hồ Tuyền Lâm") }));
  expect(api.updateTripProfile.mock.calls[0][1].request_text).toContain("không bắt buộc");
  expect(api.updateTripProfile.mock.calls[0][1]).not.toHaveProperty("start_date");
  expect(api.updateTripProfile).toHaveBeenCalledTimes(1);
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(1);
  expect(api.createTripSuggestions).toHaveBeenLastCalledWith(trip.trip_id, 2, expect.any(AbortSignal));
});
it("retains choices and answer after PATCH failure", async () => {
  const api = makeApi(); api.updateTripProfile.mockRejectedValue(new ApiClientError("unavailable", "offline"));
  mount(api);
  fireEvent.press(await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" }));
  fireEvent.changeText(screen.getByLabelText("Câu trả lời của bạn"), "Đi nhẹ nhàng");
  fireEvent.press(screen.getByText("Lưu lựa chọn và mong muốn"));
  await screen.findByText("Chưa gửi được câu trả lời");
  expect(screen.getByDisplayValue("Đi nhẹ nhàng")).toBeTruthy();
  expect(screen.getByRole("checkbox", { name: "Hồ Tuyền Lâm" }).props.accessibilityState.checked).toBe(true);
});

it("only loads suggestions for the updated profile when the user explicitly comes back from summary", async () => {
  const api = makeApi();
  api.updateTripProfile.mockResolvedValue({ ...trip, version: 3 });
  api.createTripSuggestions.mockResolvedValueOnce(available).mockResolvedValue({ ...available, profile_version: 3 });
  const view = mount(api);
  fireEvent.press(await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" }));
  fireEvent.press(screen.getByText("Lưu lựa chọn và mong muốn"));
  await waitFor(() => expect(view.navigation.navigate).toHaveBeenCalledWith("TripProfileSummary"));
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(1);
  view.focus();
  await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" });
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(2);
  expect(api.createTripSuggestions).toHaveBeenLastCalledWith(trip.trip_id, 3, expect.any(AbortSignal));
});

it("does not fetch suggestions again after a retried load and failed save", async () => {
  const api = makeApi();
  api.createTripSuggestions.mockRejectedValueOnce(new ApiClientError("unavailable", "offline"));
  api.updateTripProfile.mockRejectedValue(new ApiClientError("unavailable", "offline"));
  mount(api);
  fireEvent.press(await screen.findByText("Thử lại"));
  fireEvent.press(await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" }));
  fireEvent.press(screen.getByText("Lưu lựa chọn và mong muốn"));
  await screen.findByText("Chưa gửi được câu trả lời");
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(2); // Initial error + explicit retry only.
  expect(screen.getByRole("checkbox", { name: "Hồ Tuyền Lâm" }).props.accessibilityState.checked).toBe(true);
});

it("asks again rather than navigating if saving the selection reveals missing data", async () => {
  const api = makeApi();
  api.updateTripProfile.mockResolvedValue({ ...trip, version: 3, status: "clarifying", profile: { ...trip.profile, route: "ask_user", missing_info: ["budget"] }, clarification_questions: ["Xác nhận lại ngân sách?"] });
  const { navigation } = mount(api);
  fireEvent.press(await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" }));
  fireEvent.press(screen.getByText("Lưu lựa chọn và mong muốn"));
  await screen.findByText("Xác nhận lại ngân sách?");
  expect(navigation.navigate).not.toHaveBeenCalled();
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(1);
});
it("reuses cached suggestions and choices when revisiting the same profile version", async () => {
  const api = makeApi(); const view = mount(api);
  fireEvent.press(await screen.findByRole("checkbox", { name: "Hồ Tuyền Lâm" }));
  view.hide(); view.show();
  expect(screen.getByRole("checkbox", { name: "Hồ Tuyền Lâm" }).props.accessibilityState.checked).toBe(true);
  expect(api.createTripSuggestions).toHaveBeenCalledTimes(1);
});
it("does not render suggestions returned for another trip or version", async () => {
  const api = makeApi(); api.createTripSuggestions.mockResolvedValue({ ...available, trip_id: "another-trip" });
  mount(api);
  await screen.findByText("Chưa tải được gợi ý");
  expect(screen.queryByRole("checkbox")).toBeNull();
});

it("shows loading and cancels the pending request when leaving the screen", async () => {
  const api = makeApi();
  api.createTripSuggestions.mockImplementation(() => new Promise(() => undefined));
  const view = mount(api);
  expect(screen.getByText("Đang tìm gợi ý phù hợp…")).toBeTruthy();
  await waitFor(() => expect(api.createTripSuggestions).toHaveBeenCalledTimes(1));
  const signal = api.createTripSuggestions.mock.calls[0][2];
  view.hide();
  expect(signal?.aborted).toBe(true);
});
