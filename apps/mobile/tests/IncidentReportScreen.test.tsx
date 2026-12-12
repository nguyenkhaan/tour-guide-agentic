import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { IncidentDecision, TripApi, TripResponse } from "../src/api/client/tourGuideApi";
import { ApiClientError } from "../src/api/client/errors";
import { useAuth } from "../src/features/auth/AuthContext";
import { useTripDraft } from "../src/features/trip/TripDraftContext";
import { IncidentReportScreen } from "../src/features/incident/screens/IncidentReportScreen";

jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("../src/features/trip/TripDraftContext", () => ({ useTripDraft: jest.fn() }));

const slot = { slot_id: "s1", poi_name: "Ga Đà Lạt", start_time: "08:00", end_time: "09:00", travel_minutes_from_prev: null };
const itinerary = { trip_id: "trip-1", destination_id: "da-lat", days: [{ day_number: 1, slots: [slot, { ...slot, slot_id: "s2", poi_name: "Thác Datanla" }] }] };
const trip = { trip_id: "trip-1", version: 4, destination_id: "da-lat", itinerary, completed_slot_ids: ["s1"], validation: { is_valid: true, status: "valid" } } as unknown as TripResponse;
const pending = { trip_id: "trip-1", state_version: 6, status: "awaiting_user", decision_id: "decision-1", incident_type: "heavy_rain", affected_slot_ids: ["s2"], options: [{ option_id: "option-1", itinerary, validation: { is_valid: true }, cost_delta_vnd: null, requires_booking_change: false }] } as unknown as IncidentDecision;
const empty: IncidentDecision = { trip_id: "trip-1", state_version: 4, status: "no_pending" };

it("compares removed and added activities with the saved itinerary", async () => {
  const revised = { ...itinerary, days: [{ day_number: 1, slots: [slot, { ...slot, slot_id: "s3", poi_name: "Bảo tàng", start_time: "10:00" }] }] };
  const decision = { ...pending, options: [{ ...pending.options![0], itinerary: revised }] };
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(decision) });
  expect(await screen.findByLabelText("Đã bỏ: Thác Datanla")).toBeTruthy();
  expect(screen.getByLabelText("Đã thêm: Bảo tàng")).toBeTruthy();
  expect(screen.getByText("Đặt chỗ đã xác nhận được bảo vệ.")).toBeTruthy();
});

it("shows the original and new day when an activity moves", async () => {
  const revised = { ...itinerary, days: [{ day_number: 1, slots: [slot] }, { day_number: 2, slots: [itinerary.days[0].slots[1]] }] };
  const decision = { ...pending, options: [{ ...pending.options![0], itinerary: revised }] };
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(decision) });
  expect(await screen.findByLabelText("Đã bỏ: Thác Datanla")).toBeTruthy();
  expect(screen.getByLabelText("Đã thêm: Thác Datanla")).toBeTruthy();
});

it("shows stops only after selecting a day and aborts a pending report", async () => {
  const reportIncident = jest.fn((_trip: string, _body: unknown, signal?: AbortSignal) => new Promise<IncidentDecision>((_resolve, reject) => {
    signal?.addEventListener("abort", () => reject(new Error("cancelled")));
  }));
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(empty), reportIncident });
  fireEvent.press(await screen.findByTestId("incident-type-delay"));
  fireEvent.press(screen.getByTestId("incident-next-scope"));
  expect(screen.queryByTestId("incident-slot-s2")).toBeNull();
  fireEvent.press(screen.getByTestId("incident-day-1"));
  fireEvent.press(screen.getByTestId("incident-slot-s2"));
  fireEvent.press(screen.getByTestId("incident-next-options"));
  fireEvent.press(screen.getByTestId("incident-cancel"));
  await waitFor(() => expect(reportIncident.mock.calls[0][2]?.aborted).toBe(true));
  await screen.findByTestId("incident-day-1");
});

it("explains when no valid incident option can be generated", async () => {
  const reportIncident = jest.fn().mockRejectedValue(new ApiClientError("validation_error", "Incident planning failed", 422));
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(empty), reportIncident });
  fireEvent.press(await screen.findByTestId("incident-type-delay"));
  fireEvent.press(screen.getByTestId("incident-next-scope"));
  fireEvent.press(screen.getByTestId("incident-day-1"));
  fireEvent.press(screen.getByTestId("incident-slot-s2"));
  fireEvent.press(screen.getByTestId("incident-next-options"));
  expect(await screen.findByText("Hiện tại không có lịch trình nào" )).toBeTruthy();
  expect(screen.getByText("0")).toBeTruthy();
  fireEvent.press(screen.getByText("Quay lại báo sự cố"));
  expect(await screen.findByTestId("incident-type-delay")).toBeTruthy();
});

it("explains when only one option is available", async () => {
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(pending) });
  expect(await screen.findByText("Hiện chỉ tìm được 1 phương án phù hợp.")).toBeTruthy();
});

it("lets the user select the second resumed option", async () => {
  const options = pending.options!;
  const chooseIncident = jest.fn().mockResolvedValue({ ...trip, version: 7 });
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue({ ...pending, options: [options[0], { ...options[0], option_id: "option-2" }] }), chooseIncident });
  fireEvent.press(await screen.findByTestId("incident-option-option-2"));
  expect(screen.getByText("Có 2 phương án phù hợp để so sánh.")).toBeTruthy();
  fireEvent.press(screen.getByTestId("incident-next-confirm"));
  fireEvent.press(screen.getByTestId("incident-confirm"));
  await waitFor(() => expect(chooseIncident).toHaveBeenCalledWith("trip-1", { decision_id: "decision-1", option_id: "option-2", expected_version: 6 }));
});

function show(api: Partial<TripApi>) {
  const updateDraft = jest.fn();
  (useAuth as jest.Mock).mockReturnValue({ tripApi: api, identity: { email: "user@example.test" } });
  (useTripDraft as jest.Mock).mockReturnValue({ draft: { trip: { trip_id: "trip-1", version: 4 } }, updateDraft });
  render(<IncidentReportScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "incident", name: "IncidentReport", params: { tripId: "trip-1" } } as never} />);
  return updateDraft;
}

it("reports actual affected slots, preserves completed slots and applies only the server's confirmed choice", async () => {
  const reportIncident = jest.fn().mockResolvedValue(pending);
  const chooseIncident = jest.fn().mockResolvedValue({ ...trip, version: 7 });
  const updateDraft = show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(empty), reportIncident, chooseIncident });
  fireEvent.press(await screen.findByTestId("incident-type-heavy_rain"));
  fireEvent.press(screen.getByTestId("incident-next-scope"));
  fireEvent.press(screen.getByTestId("incident-day-1"));
  expect(screen.getByTestId("incident-slot-s1").props.accessibilityState.disabled).toBe(true);
  fireEvent.press(screen.getByTestId("incident-slot-s2"));
  fireEvent.press(screen.getByTestId("incident-next-options"));
  fireEvent.press(await screen.findByTestId("incident-option-option-1"));
  expect(reportIncident).toHaveBeenCalledWith("trip-1", { expected_version: 4, incident_type: "heavy_rain", affected_slot_ids: ["s2"] }, expect.any(AbortSignal));
  expect(screen.getByText("Chênh lệch chi phí: Chưa xác minh")).toBeTruthy();
  fireEvent.press(screen.getByTestId("incident-next-confirm"));
  expect(chooseIncident).not.toHaveBeenCalled();
  fireEvent.press(screen.getByTestId("incident-confirm"));
  expect(await screen.findByTestId("incident-done")).toBeTruthy();
  expect(chooseIncident).toHaveBeenCalledWith("trip-1", { decision_id: "decision-1", option_id: "option-1", expected_version: 6 });
  expect(updateDraft).toHaveBeenCalledWith(expect.objectContaining({ trip: expect.objectContaining({ version: 7 }) }));
});

it("resumes the server's pending decision, handles conflict without claiming success and reloads", async () => {
  const resumeIncident = jest.fn().mockResolvedValue(pending);
  const chooseIncident = jest.fn().mockRejectedValue(new ApiClientError("conflict", "private details", 409));
  const updateDraft = show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident, chooseIncident });
  fireEvent.press(await screen.findByTestId("incident-option-option-1"));
  fireEvent.press(screen.getByTestId("incident-next-confirm"));
  fireEvent.press(screen.getByTestId("incident-confirm"));
  expect(await screen.findByText("Lịch trình hoặc quyết định đã thay đổi. Tải lại để tiếp tục.")).toBeTruthy();
  expect(screen.queryByTestId("incident-done")).toBeNull();
  expect(screen.queryByText("private details")).toBeNull();
  expect(updateDraft).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Tải lại tiến trình"));
  await waitFor(() => expect(resumeIncident).toHaveBeenCalledTimes(2));
  expect(await screen.findByTestId("incident-option-option-1")).toBeTruthy();
});

it("explains the actual request phase while waiting for incident options", async () => {
  let finish!: (value: IncidentDecision) => void;
  const reportIncident = jest.fn().mockReturnValue(new Promise<IncidentDecision>((resolve) => { finish = resolve; }));
  show({ getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(empty), reportIncident });
  fireEvent.press(await screen.findByTestId("incident-type-heavy_rain"));
  fireEvent.press(screen.getByTestId("incident-next-scope"));
  fireEvent.press(screen.getByTestId("incident-day-1"));
  fireEvent.press(screen.getByTestId("incident-slot-s2"));
  fireEvent.press(screen.getByTestId("incident-next-options"));
  expect(screen.getByText("Tiến trình xử lý sự cố")).toBeTruthy();
  expect(screen.getByText("1. Đã gửi sự cố và phần lịch bị ảnh hưởng")).toBeTruthy();
  expect(screen.getByText("Đang tìm phương án điều chỉnh cho phần lịch đã chọn…")).toBeTruthy();
  finish(pending);
  expect(await screen.findByTestId("incident-option-option-1")).toBeTruthy();
  expect(screen.queryByText("Đang tìm phương án điều chỉnh cho phần lịch đã chọn…")).toBeNull();
});

it("sends legacy itineraries to a full re-optimization instead of a reload loop", async () => {
  const reportIncident = jest.fn().mockRejectedValue(new ApiClientError("conflict", "Saved itinerary must be re-optimized before reporting", 409));
  const navigate = jest.fn();
  (useAuth as jest.Mock).mockReturnValue({ tripApi: { getTrip: jest.fn().mockResolvedValue(trip), resumeIncident: jest.fn().mockResolvedValue(empty), reportIncident }, identity: { email: "user@example.test" } });
  (useTripDraft as jest.Mock).mockReturnValue({ draft: { trip: { trip_id: "trip-1", version: 4 } }, updateDraft: jest.fn() });
  render(<IncidentReportScreen navigation={{ goBack: jest.fn(), navigate } as never} route={{ key: "incident", name: "IncidentReport", params: { tripId: "trip-1" } } as never} />);
  fireEvent.press(await screen.findByTestId("incident-type-heavy_rain"));
  fireEvent.press(screen.getByTestId("incident-next-scope"));
  fireEvent.press(screen.getByTestId("incident-day-1"));
  fireEvent.press(screen.getByTestId("incident-slot-s2"));
  fireEvent.press(screen.getByTestId("incident-next-options"));
  expect(await screen.findByText(/được tạo theo quy tắc cũ/)).toBeTruthy();
  expect(screen.queryByText("Tải lại tiến trình")).toBeNull();
  fireEvent.press(screen.getByTestId("incident-replan-entry"));
  expect(navigate).toHaveBeenCalledWith("ItineraryEdit", { tripId: "trip-1", initialMode: "replan" });
});
