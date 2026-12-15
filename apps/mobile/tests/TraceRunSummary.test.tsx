import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { TraceSummaryResponse } from "../src/api/client/tourGuideApi";
import { TraceSummaryScreen } from "../src/features/trace/screens/TraceSummaryScreen";
import type { RootStackParamList } from "../src/navigation/types";

const mockApi = { getTraceSummary: jest.fn(), getTrip: jest.fn() };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi }) }));

const summary = (node = "planner"): TraceSummaryResponse => ({
  destination_id: "da-lat", trip_id: "trip-1", run_id: null,
  cost_status: "unavailable", total_api_cost_usd: null, truncated: true,
  items: [{ event_id: "event-1", feature: "itinerary", event_type: "tool_call", node, tool_name: "weather",
    run_id: "run-1", trip_id: "trip-1", timestamp: "2026-11-30T00:00:00Z",
    status: "error", code: "timeout", attempt: 2, retry_count: 1,
    fallback_used: true, data_status: "cached", input_tokens: null, api_cost_usd: null }]
});
const navigation = { goBack: jest.fn() } as never;
function view(params: RootStackParamList["TraceSummary"]) {
  return <TraceSummaryScreen navigation={navigation} route={{ key: "trace", name: "TraceSummary", params }} />;
}
beforeEach(() => {
  mockApi.getTraceSummary.mockReset().mockResolvedValue(summary());
  mockApi.getTrip.mockReset().mockResolvedValue({ destination_id: "nha-trang" });
});
afterEach(cleanup);

it("shows guidance without fetching for an unselected route", () => {
  render(view(undefined));
  expect(screen.getByText("Chọn chuyến đi để xem tiến trình")).toBeTruthy();
  expect(mockApi.getTraceSummary).not.toHaveBeenCalled();
});

it("loads the selected trip and renders safe event metadata with unknown measurements", async () => {
  render(view({ tripId: "trip-1", destinationId: "da-lat" }));
  expect(screen.getByLabelText("Đang tải tiến trình…")).toBeTruthy();
  expect(await screen.findByText("Bước: Lập kế hoạch")).toBeTruthy();
  expect(mockApi.getTraceSummary).toHaveBeenCalledWith({ trip_id: "trip-1", destination_id: "da-lat" });
  for (const label of ["Công cụ: Tra cứu thời tiết", "Lỗi: Hết thời gian chờ", "Lần thực hiện: 2 · Số lần thử lại: 1", "Phương án dự phòng: Có", "Dữ liệu: Bộ nhớ đệm", "Bản tóm tắt đã rút gọn; chưa hiển thị đầy đủ các bước."]) {
    expect(screen.getByText(label)).toBeTruthy();
  }
  expect(screen.queryByText("Demo")).toBeNull();
  expect(screen.queryByText(/^Token đầu vào:/)).toBeNull();
  expect(screen.queryByText(/^Chi phí \(USD\):/)).toBeNull();
});

it("supports run selection and resolves a legacy trip's destination from the API", async () => {
  const result = render(view({ tripId: "trip-1" }));
  await waitFor(() => expect(mockApi.getTraceSummary).toHaveBeenCalledWith({ trip_id: "trip-1", destination_id: "nha-trang" }));
  result.rerender(view({ runId: "run-2", destinationId: "da-lat" }));
  await waitFor(() => expect(mockApi.getTraceSummary).toHaveBeenLastCalledWith({ run_id: "run-2", destination_id: "da-lat" }));
});

it("does not guess a destination when the trip has none", async () => {
  mockApi.getTrip.mockResolvedValue({ destination_id: null });
  render(view({ tripId: "trip-1" }));
  expect(await screen.findByText("Chọn chuyến đi để xem tiến trình")).toBeTruthy();
  expect(mockApi.getTraceSummary).not.toHaveBeenCalled();
});

it("requires a destination for run-only routes", () => {
  render(view({ runId: "run-1" }));
  expect(screen.getByText("Chọn chuyến đi để xem tiến trình")).toBeTruthy();
  expect(mockApi.getTrip).not.toHaveBeenCalled();
  expect(mockApi.getTraceSummary).not.toHaveBeenCalled();
});

it.each([
  ["unauthorized", "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."],
  ["validation_error", "Thông tin chuyến đi hoặc lần chạy chưa hợp lệ."],
  ["conflict", "Tiến trình đã thay đổi. Vui lòng thử lại."],
  ["unavailable", "Chưa kết nối được dịch vụ tiến trình. Vui lòng thử lại."]
] as const)("handles %s safely and retries", async (kind, message) => {
  mockApi.getTraceSummary.mockRejectedValueOnce(new ApiClientError(kind, "RAW_PRIVATE_PAYLOAD"));
  render(view({ tripId: "trip-1", destinationId: "da-lat" }));
  expect(await screen.findByText(message)).toBeTruthy();
  expect(screen.queryByText("RAW_PRIVATE_PAYLOAD")).toBeNull();
  fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
  expect(await screen.findByText("Bước: Lập kế hoạch")).toBeTruthy();
});

it("shows an empty summary without inventing steps", async () => {
  mockApi.getTraceSummary.mockResolvedValue({ ...summary(), items: [], truncated: false });
  render(view({ tripId: "trip-1", destinationId: "da-lat" }));
  expect(await screen.findByText("Chưa có tiến trình")).toBeTruthy();
  expect(screen.queryByText("Bước: Lập kế hoạch")).toBeNull();
});

it("renders reviewer decisions and genuine zero values without exposing extra payload fields", async () => {
  const data = summary();
  mockApi.getTraceSummary.mockResolvedValue({ ...data, cost_status: "complete", total_api_cost_usd: 0, truncated: false,
    items: [{ ...data.items[0], event_type: "review_finding", node: "safety_reviewer", round: 2,
      decision: "request_changes", rule: "opening_hours", status: "success", code: null,
      input_tokens: 0, output_tokens: 0, cached_input_tokens: 0, api_cost_usd: 0,
      token_source: "provider", cost_status: "estimated", fallback_used: false, attempt: 1, retry_count: 0,
      payload: { prompt: "RAW_PRIVATE_PAYLOAD" } },
      { ...data.items[0], event_id: "model-event", event_type: "model_call", node: "draft_itinerary",
        input_tokens: 0, output_tokens: 0, cached_input_tokens: 0, api_cost_usd: 0,
        token_source: "provider", cost_status: "estimated" }]
  });
  render(view({ tripId: "trip-1", destinationId: "da-lat", runId: "run-1" }));
  expect(await screen.findByText("Người đánh giá: Đánh giá an toàn")).toBeTruthy();
  for (const label of ["Bước: Soạn lịch trình", "Vòng đánh giá: 2", "Kết luận: Cần điều chỉnh", "Quy tắc kiểm tra: Giờ mở cửa", "Token đầu vào: 0", "Chi phí (USD): 0", "Tổng chi phí (USD): 0", "Nguồn chi phí: Ước tính", "Nguồn token: Nhà cung cấp"]) {
    expect(screen.getByText(label)).toBeTruthy();
  }
  expect(mockApi.getTraceSummary).toHaveBeenCalledWith({ destination_id: "da-lat", trip_id: "trip-1", run_id: "run-1" });
  expect(screen.queryByText(/RAW_PRIVATE_PAYLOAD/)).toBeNull();
});

it("does not fetch a stale trip summary after its destination lookup completes", async () => {
  let finish!: (value: { destination_id: string }) => void;
  mockApi.getTrip.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
  const result = render(view({ tripId: "old-trip" }));
  result.rerender(view({ runId: "new-run", destinationId: "da-lat" }));
  await screen.findByText("Bước: Lập kế hoạch");
  await act(async () => finish({ destination_id: "nha-trang" }));
  expect(mockApi.getTraceSummary).toHaveBeenCalledTimes(1);
  expect(mockApi.getTraceSummary).toHaveBeenCalledWith({ destination_id: "da-lat", run_id: "new-run" });
});

it("limits model usage to model calls and distinguishes unknown from unavailable data", async () => {
  const data = summary();
  mockApi.getTraceSummary.mockResolvedValue({ ...data, items: [
    { ...data.items[0], event_id: "workflow", event_type: "workflow_step", node: "draft_itinerary", status: "unknown" },
    { ...data.items[0], event_id: "unknown-tool", data_status: "unknown" },
    { ...data.items[0], event_id: "unavailable-tool", data_status: "unavailable" },
    { ...data.items[0], event_id: "model", event_type: "model_call", node: "draft_itinerary", token_source: "unavailable", cost_status: "unavailable" }
  ] });
  render(view({ tripId: "trip-1", destinationId: "da-lat" }));
  expect(await screen.findByText("Token đầu vào: Chưa có dữ liệu")).toBeTruthy();
  expect(screen.getAllByText(/^Token đầu vào:/)).toHaveLength(1);
  expect(screen.getAllByText(/^Chi phí \(USD\):/)).toHaveLength(1);
  expect(screen.getAllByText(/^Phương án dự phòng:/)).toHaveLength(2);
  expect(screen.getByText("Trạng thái: Chưa xác định")).toBeTruthy();
  expect(screen.getByText("Dữ liệu: Chưa xác định")).toBeTruthy();
  expect(screen.getByText("Dữ liệu: Chưa khả dụng")).toBeTruthy();
  expect(screen.getByText("Nguồn chi phí: Chưa khả dụng")).toBeTruthy();
});

it.each([
  ["confirm", "Xác nhận đặt chỗ"], ["cancel", "Hủy đặt chỗ"],
  ["confirmed", "Đã xác nhận đặt chỗ"], ["cancelled", "Đã hủy đặt chỗ"]
])("renders approval action %s in readable copy", async (action, label) => {
  const data = summary();
  mockApi.getTraceSummary.mockResolvedValue({ ...data, items: [{ ...data.items[0],
    event_type: "approval_decision", node: "booking", action, decision: "approved" }] });
  render(view({ tripId: "trip-1", destinationId: "da-lat" }));
  expect(await screen.findByText(`Đặt chỗ mô phỏng: ${label}`)).toBeTruthy();
  expect(screen.getByText("Kết luận: Đã chấp thuận")).toBeTruthy();
});

it.each([["approve", "Đồng ý"], ["request_changes", "Cần điều chỉnh"], ["rejected", "Đã từ chối"]])(
  "renders reviewer verdict %s", async (decision, label) => {
    const data = summary();
    mockApi.getTraceSummary.mockResolvedValue({ ...data, items: [{ ...data.items[0],
      event_type: "review_finding", node: "budget_checker", decision }] });
    render(view({ tripId: "trip-1", destinationId: "da-lat" }));
    expect(await screen.findByText(`Kết luận: ${label}`)).toBeTruthy();
    expect(screen.getByText("Người đánh giá: Kiểm tra ngân sách")).toBeTruthy();
  }
);

it("ignores stale responses when destination or trip changes", async () => {
  let finish!: (value: TraceSummaryResponse) => void;
  mockApi.getTraceSummary.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
  const result = render(view({ tripId: "trip-1", destinationId: "da-lat" }));
  await waitFor(() => expect(mockApi.getTraceSummary).toHaveBeenCalledTimes(1));
  mockApi.getTraceSummary.mockResolvedValue({ ...summary("reviewer"), destination_id: "nha-trang", trip_id: "trip-2" });
  result.rerender(view({ tripId: "trip-2", destinationId: "nha-trang" }));
  expect(await screen.findByText("Bước: reviewer")).toBeTruthy();
  await act(async () => finish(summary("stale")));
  expect(screen.queryByText("Bước: stale")).toBeNull();
  result.rerender(view(undefined));
  expect(screen.queryByText("Bước: reviewer")).toBeNull();
});
