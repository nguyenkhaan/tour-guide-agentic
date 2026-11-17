import { fireEvent, render, screen } from "@testing-library/react-native";

import type { TripAlert, TripReviews } from "../src/api/client/tourGuideApi";
import { ReviewSummary } from "../src/features/trip/components/ReviewSummary";
import { TripAlertRow } from "../src/features/trip/components/TripAlertRow";

const reviews: TripReviews = {
  completion_status: "complete",
  destination_id: "da-lat",
  has_high_findings: true,
  missing_reviewers: [],
  reports: [{ reviewer: "safety_reviewer", verdict: "request_changes", findings: [{ message: "Cần kiểm tra điểm dừng ngoài trời.", rule: "weather", severity: "medium", slot_ref: "slot-1", suggestion: "Theo dõi thời tiết." }] }],
  review_round: 2,
  trip_id: "trip-1",
  version: 3
};

const alert: TripAlert = {
  alert_type: "weather",
  created_at: "2026-11-18T00:00:00Z",
  destination_id: "da-lat",
  message: "Dự báo chưa khả dụng cho ngày đầu tiên.",
  resolved_at: null,
  severity: "warning",
  source_ref: null,
  status: "open",
  trip_alert_id: "alert-1",
  trip_id: "trip-1"
};

it("renders review findings compactly and exposes the alert resolve action", () => {
  const onResolve = jest.fn();
  render(<><ReviewSummary reviews={reviews} /><TripAlertRow alert={alert} onResolve={onResolve} /></>);
  expect(screen.getByTestId("trip-review-summary")).toBeTruthy();
  expect(screen.getByText("Có lưu ý cần xem trước khi khởi hành.")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Đã xem" }));
  expect(onResolve).toHaveBeenCalledWith("alert-1");
});

it("never renders backend alert text or codes", () => {
  render(<TripAlertRow alert={{ ...alert, alert_type: "weather_rain_v2", message: "Raw backend text for da-lat:poi:001" }} />);
  expect(screen.getByText("Cảnh báo thời tiết")).toBeTruthy();
  expect(screen.queryByText(/da-lat:poi:001/)).toBeNull();
  expect(screen.queryByText(/weather_rain_v2/)).toBeNull();
});
