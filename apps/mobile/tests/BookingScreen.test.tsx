import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { BookingApi, BookingHold, BookingRecord } from "../src/api/client/bookingApi";
import { ApiClientError } from "../src/api/client/errors";
import { useAuth } from "../src/features/auth/AuthContext";
import { BookingScreen } from "../src/features/booking/BookingScreen";

jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: jest.fn() }));

const quote: BookingHold = {
  trip_id: "trip-1", destination_id: "da-lat", hold_id: "hold-1", option_id: "option-1",
  price_vnd: 900000, cancellation_policy: "Hủy miễn phí trong mô phỏng", total_planned_cost_vnd: 1000000,
  budget_remaining_vnd: 4000000, over_budget: false, price_changed: "none", expires_at: "2099-12-01T00:00:00Z"
};
const record: BookingRecord = { ...quote, booking_id: "booking-1", status: "confirmed" };
function fixture(): jest.Mocked<BookingApi> {
  return {
    history: jest.fn().mockResolvedValue({ trip_id: "trip-1", destination_id: "da-lat", items: [] }),
    search: jest.fn().mockResolvedValue({ trip_id: "trip-1", destination_id: "da-lat", items: [{ option_id: "option-1", name: "Mock stay", price_vnd: quote.price_vnd, cancellation_policy: quote.cancellation_policy }], total_planned_cost_vnd: 100000, budget_remaining_vnd: 4900000 }),
    hold: jest.fn().mockResolvedValue(quote), refreshHold: jest.fn().mockResolvedValue(quote),
    releaseHold: jest.fn().mockResolvedValue({ trip_id: "trip-1", destination_id: "da-lat", hold_id: quote.hold_id, released: true }),
    approve: jest.fn().mockResolvedValue({ approval_id: "synthetic-approval", expires_at: "2099-12-01T00:00:00Z" }),
    confirm: jest.fn().mockResolvedValue(record), cancel: jest.fn().mockResolvedValue({ ...record, status: "cancelled" })
  };
}
function show(api: BookingApi) {
  (useAuth as jest.Mock).mockReturnValue({ bookingApi: api, identity: { email: "a@example.test" } });
  return render(<BookingScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "booking", name: "Booking", params: { tripId: "trip-1" } }} />);
}
async function reviewHold() {
  fireEvent.press(await screen.findByText("Giữ chỗ giả lập"));
  fireEvent.press(await screen.findByText("Đồng ý giá và đặt chỗ"));
}

it("only requests approval after the owner accepts the displayed price and action", async () => {
  const api = fixture(); show(api);
  await reviewHold();
  expect(api.approve).not.toHaveBeenCalled();
  expect(api.confirm).not.toHaveBeenCalled();
  const agree = screen.getByText("Xác nhận giá giả lập");
  fireEvent.press(agree);
  fireEvent.press(agree);
  await screen.findByText("Đã xác nhận giả lập");
  expect(api.approve).toHaveBeenCalledWith("trip-1", expect.objectContaining({ action: "confirm", hold_id: quote.hold_id, displayed_price_vnd: 900000, displayed_total_planned_cost_vnd: 1000000 }));
  expect(api.confirm).toHaveBeenCalledTimes(1);
});

it("refreshes a changed quote and requires fresh explicit confirmation", async () => {
  const api = fixture();
  api.approve.mockRejectedValueOnce(new ApiClientError("conflict", "price changed", 409));
  api.refreshHold.mockResolvedValue({ ...quote, price_vnd: 950000, total_planned_cost_vnd: 1050000, price_changed: "increased" });
  show(api); await reviewHold();
  fireEvent.press(screen.getByText("Xác nhận giá giả lập"));
  await screen.findByText("Giá đã thay đổi; cần xác nhận lại");
  expect(api.confirm).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Đồng ý giá và đặt chỗ"));
  fireEvent.press(screen.getByText("Xác nhận giá giả lập"));
  await screen.findByText("Đã xác nhận giả lập");
  expect(api.approve.mock.calls[1][1]).toEqual(expect.objectContaining({ displayed_price_vnd: 950000, displayed_total_planned_cost_vnd: 1050000 }));
  expect(api.approve.mock.calls[1][1].idempotency_key).not.toBe(api.approve.mock.calls[0][1].idempotency_key);
});

it("replays the exact confirmation after an uncertain network result", async () => {
  const api = fixture();
  api.confirm.mockRejectedValueOnce(new ApiClientError("unavailable", "network"));
  show(api); await reviewHold();
  fireEvent.press(screen.getByText("Xác nhận giá giả lập"));
  fireEvent.press(await screen.findByText("Thử lại giao dịch"));
  await screen.findByText("Đã xác nhận giả lập");
  expect(api.approve).toHaveBeenCalledTimes(1);
  expect(api.confirm.mock.calls[1]).toEqual(api.confirm.mock.calls[0]);
});

it("restores confirmed bookings and requires separate approval to cancel", async () => {
  const api = fixture();
  api.history.mockResolvedValue({ trip_id: "trip-1", destination_id: "da-lat", items: [record] });
  show(api);
  fireEvent.press(await screen.findByText("Hủy đặt chỗ giả lập"));
  expect(api.cancel).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Đồng ý hủy giả lập"));
  await screen.findByText("Đã hủy giả lập");
  expect(api.approve).toHaveBeenCalledWith("trip-1", expect.objectContaining({ action: "cancel", booking_id: record.booking_id, displayed_price_vnd: record.price_vnd }));
});

it("reuses a hold request key after a lost response and never invents success", async () => {
  const api = fixture();
  api.hold.mockRejectedValueOnce(new ApiClientError("unavailable", "network"));
  show(api);
  fireEvent.press(await screen.findByText("Giữ chỗ giả lập"));
  await screen.findByText(/Chưa giữ được chỗ/);
  expect(screen.queryByTestId("booking-hold")).toBeNull();
  fireEvent.press(screen.getByText("Giữ chỗ giả lập"));
  await screen.findByTestId("booking-hold");
  expect(api.hold.mock.calls[1]).toEqual(api.hold.mock.calls[0]);
});

it("does not expose a previous owner's pending quote after account switch", async () => {
  const api = fixture(); const view = show(api);
  fireEvent.press(await screen.findByText("Giữ chỗ giả lập"));
  await screen.findByTestId("booking-hold");
  (useAuth as jest.Mock).mockReturnValue({ bookingApi: { ...fixture(), history: jest.fn().mockResolvedValue({ items: [] }) }, identity: { email: "b@example.test" } });
  view.rerender(<BookingScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "booking", name: "Booking", params: { tripId: "trip-1" } }} />);
  await waitFor(() => expect(screen.queryByTestId("booking-hold")).toBeNull());
  expect(api.approve).not.toHaveBeenCalled();
});

it("drops an expired hold without confirming and asks to reload before choosing again", async () => {
  const api = fixture();
  api.approve.mockRejectedValue(new ApiClientError("conflict", "expired", 409));
  api.refreshHold.mockRejectedValue(new ApiClientError("conflict", "expired", 409));
  show(api); await reviewHold();
  fireEvent.press(screen.getByText("Xác nhận giá giả lập"));
  await screen.findByText(/Phiên giữ chỗ không còn khả dụng/);
  expect(screen.queryByTestId("booking-hold")).toBeNull();
  expect(api.confirm).not.toHaveBeenCalled();
});

it("releases the hold on the server before returning to options", async () => {
  const api = fixture();
  show(api);
  fireEvent.press(await screen.findByText("Giữ chỗ giả lập"));
  await screen.findByTestId("booking-hold");
  fireEvent.press(screen.getByText("Hủy giữ chỗ"));
  await screen.findByText("Giữ chỗ giả lập");
  expect(screen.queryByTestId("booking-hold")).toBeNull();
  expect(api.releaseHold).toHaveBeenCalledWith("trip-1", { hold_id: quote.hold_id });
});

it("keeps the hold visible and shows an error when server release fails", async () => {
  const api = fixture();
  api.releaseHold.mockRejectedValueOnce(new ApiClientError("unavailable", "network"));
  show(api);
  fireEvent.press(await screen.findByText("Giữ chỗ giả lập"));
  await screen.findByTestId("booking-hold");
  fireEvent.press(screen.getByText("Hủy giữ chỗ"));
  await screen.findByText(/Chưa hủy được giữ chỗ trên máy chủ/);
  expect(screen.getByTestId("booking-hold")).toBeTruthy();
});
