import { fireEvent, render, screen } from "@testing-library/react-native";

import type { TripAlert, TripReviews } from "../src/api/client/tourGuideApi";
import { findReviewDetails, ReviewSummary } from "../src/features/trip/components/ReviewSummary";
import { TripAlertRow } from "../src/features/trip/components/TripAlertRow";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";

const days = getItineraryFixture("valid", "da-lat").itinerary.days;
const firstSlot = days[0].slots[0];
const nextDaySlot = days[1].slots[0];
const finding = {
  message: "Synthetic backend text",
  rule: "active_restriction",
  severity: "high",
  slot_ref: nextDaySlot.slot_id,
  suggestion: "Synthetic backend suggestion"
} as const;

const reviews: TripReviews = {
  completion_status: "incomplete",
  destination_id: "da-lat",
  has_high_findings: true,
  missing_reviewers: ["local_expert", "budget_checker"],
  reports: [{ reviewer: "safety_reviewer", verdict: "request_changes", findings: [finding] }],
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

it("renders findings and exposes the alert resolve action", () => {
  const onResolve = jest.fn();
  render(<><ReviewSummary details={findReviewDetails(reviews, days)} reviews={reviews} /><TripAlertRow alert={alert} onResolve={onResolve} /></>);
  expect(screen.getAllByText("Chưa nhận được kết quả")).toHaveLength(2);
  expect(screen.queryByText("Đạt")).toBeNull();
  expect(screen.getByText("Có lưu ý cần xem trước khi khởi hành.")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Đã xem" }));
  expect(onResolve).toHaveBeenCalledWith("alert-1");
});

it("keeps findings for the same rule separate and displays the high finding remaining in round two", () => {
  const round1: TripReviews = {
    ...reviews,
    review_round: 1,
    reports: [{
      ...reviews.reports[0],
      findings: [
        { ...finding, severity: "medium", slot_ref: firstSlot.slot_id },
        finding,
        { ...finding, severity: "low", slot_ref: "removed-slot" }
      ]
    }]
  };
  const onSelectSlot = jest.fn();
  const summary = (snapshot: TripReviews) => (
    <ReviewSummary details={findReviewDetails(snapshot, days)} onSelectSlot={onSelectSlot} reviews={snapshot} />
  );
  const { rerender } = render(summary(round1));

  expect(screen.getByText("Kết quả kiểm tra · vòng 1")).toBeTruthy();
  expect(screen.getByText("Hoạt động liên quan không còn trong lịch trình này.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Mức thấp/ })).toBeNull();
  fireEvent.press(screen.getByRole("button", { name: /Mức trung bình.*Ngày 1/ }));
  fireEvent.press(screen.getByRole("button", { name: /Mức cao.*Ngày 2/ }));
  expect(onSelectSlot.mock.calls).toEqual([[firstSlot.slot_id], [nextDaySlot.slot_id]]);
  expect(screen.queryByText(/Synthetic backend/)).toBeNull();

  rerender(summary(reviews));
  expect(screen.getByText("Kết quả kiểm tra · vòng 2")).toBeTruthy();
  expect(screen.getByRole("button", { name: /Mức cao.*Ngày 2/ })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Mức trung bình/ })).toBeNull();
});

it("never renders backend alert text or codes", () => {
  render(<TripAlertRow alert={{ ...alert, alert_type: "weather_rain_v2", message: "Raw backend text for da-lat:poi:001" }} />);
  expect(screen.getByText("Cảnh báo thời tiết")).toBeTruthy();
  expect(screen.queryByText(/da-lat:poi:001/)).toBeNull();
  expect(screen.queryByText(/weather_rain_v2/)).toBeNull();
});
