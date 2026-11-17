import type { TripAlert, TripReviews } from "../../../api/client/tourGuideApi";

/**
 * Labeled demo data shown only when the review/alert APIs are unreachable (unavailable/server).
 * Rendered under a DemoBanner, never written back to the backend.
 */
export function demoTripReviews(tripId: string, destinationId: string): TripReviews {
  return {
    trip_id: tripId,
    destination_id: destinationId,
    version: 0,
    review_round: 1,
    completion_status: "incomplete",
    has_high_findings: false,
    missing_reviewers: ["safety_reviewer"],
    reports: [
      { reviewer: "local_expert", verdict: "approve", findings: [] },
      { reviewer: "budget_checker", verdict: "request_changes", findings: [{ rule: "budget_incomplete", severity: "medium", slot_ref: "demo", message: "demo", suggestion: "demo" }] }
    ]
  } as TripReviews;
}

export function demoTripAlerts(tripId: string, destinationId: string): TripAlert[] {
  return [{
    trip_alert_id: "demo-alert-weather",
    trip_id: tripId,
    destination_id: destinationId,
    alert_type: "weather",
    severity: "warning",
    message: "demo",
    source_ref: null,
    status: "open",
    created_at: new Date().toISOString(),
    resolved_at: null
  } as TripAlert];
}
