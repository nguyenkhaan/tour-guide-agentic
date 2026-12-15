import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { TraceSummaryItem, TripApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { TraceSummaryScreen } from "../src/features/trace/screens/TraceSummaryScreen";

const event: TraceSummaryItem = {
  event_id: "event-1", run_id: "run-1", feature: "itinerary", node: "draft_itinerary", event_type: "model_call",
  status: "success", duration_ms: 15, code: null, created_at: "2026-11-28T00:00:00Z"
};

function show(api: Partial<TripApi>, tripId?: string) {
  return render(<AuthProvider tripApi={api as TripApi}>
    <TraceSummaryScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "trace", name: "TraceSummary", params: tripId ? { tripId } : undefined } as never} />
  </AuthProvider>);
}

it("shows the timeline when optional cost requests fail and does not refetch cost on pagination", async () => {
  const listTripTraces = jest.fn()
    .mockResolvedValueOnce({ items: [event], next_cursor: "cursor" })
    .mockResolvedValueOnce({ items: [{ ...event, event_id: "event-2" }], next_cursor: null });
  const getTrip = jest.fn().mockRejectedValue(new Error("synthetic summary failure"));
  const getTraceSummary = jest.fn();
  show({ listTripTraces, getTrip, getTraceSummary }, "trip-1");
  expect((await screen.findAllByText("Hoàn tất")).length).toBeGreaterThan(0);
  fireEvent.press(screen.getByText("Tải thêm tiến trình"));
  await waitFor(() => expect(listTripTraces).toHaveBeenCalledTimes(2));
  expect(getTrip).toHaveBeenCalledTimes(1);
  expect(getTraceSummary).not.toHaveBeenCalled();
});

it("loads a trip's real trace and paginates without displaying raw ids", async () => {
  const listTripTraces = jest.fn().mockResolvedValueOnce({ items: [event], next_cursor: "cursor" }).mockResolvedValueOnce({ items: [{ ...event, event_id: "event-2", run_id: "run-2", node: null, status: "unavailable" }], next_cursor: null });
  show({ listTripTraces }, "trip-1");
  expect(await screen.findByText("Soạn lịch trình")).toBeTruthy();
  expect(screen.getAllByText("Hoàn tất").length).toBeGreaterThan(0);
  expect(screen.queryByText("run-1")).toBeNull();
  fireEvent.press(screen.getByText("Tải thêm tiến trình"));
  expect(await screen.findByText("Không khả dụng")).toBeTruthy();
  expect(screen.getByText("Cần kiểm tra")).toBeTruthy();
  expect(listTripTraces).toHaveBeenLastCalledWith("trip-1", { limit: 30, cursor: "cursor" });
  fireEvent.press(screen.getByText("Lần xử lý 2"));
  expect(screen.queryByText("Soạn lịch trình")).toBeNull();
});

it("keeps rich model metadata on both pages when loading more trace events", async () => {
  const rich = { event_id: event.event_id, run_id: "run-1", trip_id: "trip-1", timestamp: event.created_at,
    node: "draft_itinerary", event_type: "model_call" as const, status: "success" as const, input_tokens: 42 };
  const listTripTraces = jest.fn()
    .mockResolvedValueOnce({ items: [{ ...event, summary: rich }], next_cursor: "cursor" })
    .mockResolvedValueOnce({ items: [{ ...event, event_id: "event-2", summary: { ...rich, event_id: "event-2", input_tokens: 7, attempt: 2, retry_count: 1 } }], next_cursor: null });
  show({ listTripTraces }, "trip-1");
  expect(await screen.findByText("Token đầu vào: 42")).toBeTruthy();
  fireEvent.press(screen.getByText("Tải thêm tiến trình"));
  expect(await screen.findByText("Token đầu vào: 7")).toBeTruthy();
  expect(screen.getByText("Token đầu vào: 42")).toBeTruthy();
  expect(screen.getByText("Lần thực hiện: 2 · Số lần thử lại: 1")).toBeTruthy();
  expect(listTripTraces).toHaveBeenLastCalledWith("trip-1", { limit: 30, cursor: "cursor" });
});

it("selects a trip from profile, reports failure and retries to an empty state", async () => {
  const listTrips = jest.fn().mockResolvedValue({ items: [{ trip_id: "trip-1", title: "Chuyến thử" }] });
  const listTripTraces = jest.fn().mockRejectedValueOnce(new Error("private failure")).mockResolvedValueOnce({ items: [], next_cursor: null });
  show({ listTrips, listTripTraces });
  fireEvent.press(await screen.findByText("Chuyến thử"));
  expect(await screen.findByText("Không thể tải tiến trình")).toBeTruthy();
  expect(screen.queryByText("private failure")).toBeNull();
  fireEvent.press(screen.getByText("Thử lại"));
  await waitFor(() => expect(screen.getByText("Chưa có tiến trình được ghi nhận")).toBeTruthy());
});
