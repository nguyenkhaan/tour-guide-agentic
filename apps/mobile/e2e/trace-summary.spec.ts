import { expect, test } from "@playwright/test";

import { createTourGuideApi } from "../src/api/client/tourGuideApi";
import type { TraceSummaryResponse } from "../src/api/client/tourGuideApi";

test.skip(process.env.TRACE_E2E_HTTP !== "1", "Opt-in real API/PostgreSQL trace journey");

test("stored trip trace reaches mobile UI through real authenticated HTTP", async ({ page }, testInfo) => {
  const baseUrl = process.env.EXPO_PUBLIC_API_BASE_URL;
  const email = process.env.TRACE_E2E_EMAIL;
  const password = process.env.TRACE_E2E_PASSWORD;
  const tripId = process.env.TRACE_E2E_TRIP_ID;
  if (!baseUrl || !email || !password || !tripId) {
    throw new Error("Set EXPO_PUBLIC_API_BASE_URL, TRACE_E2E_EMAIL, TRACE_E2E_PASSWORD and TRACE_E2E_TRIP_ID for an isolated test account and prepared trip with stored trace events");
  }

  // Read the prepared trip from the real service; this test neither seeds nor intercepts responses.
  const access = (await createTourGuideApi({ baseUrl }).login({ email, password })).access_token;
  const api = createTourGuideApi({ baseUrl, getAccessToken: () => access });
  const trip = await api.getTrip(tripId);
  if (!trip.destination_id) throw new Error("The prepared trace trip requires a destination");
  const expected = await api.getTraceSummary!({ trip_id: tripId, destination_id: trip.destination_id });
  expect(expected.items.length > 0, "Prepared trip must have real persisted trace events").toBe(true);

  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByTestId("email-input").fill(email);
  await page.getByTestId("password-input").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByTestId("bottom-tab-plan").last().click();
  await page.getByTestId(`plan-card-${tripId}`).click();
  await expect(page.getByTestId("itinerary-result-screen").last()).toBeVisible();

  const responsePromise = page.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/trips/trace-summary" && response.request().method() === "GET"
  );
  await page.getByRole("button", { name: "Tiến trình xử lý", exact: true }).click();
  const response = await responsePromise;
  const query = new URL(response.url()).searchParams;
  expect(query.get("trip_id") === tripId).toBe(true);
  expect(query.get("destination_id") === trip.destination_id).toBe(true);
  expect(query.has("technical")).toBe(false);
  expect(response.ok()).toBe(true);
  const summary: TraceSummaryResponse = await response.json();
  expect(summary.items.length).toBe(expected.items.length);
  expect(summary.items.every((event) => !Object.hasOwn(event, "payload"))).toBe(true);

  const trace = page.getByTestId("trace-summary-screen").last();
  await expect(trace).toBeVisible();
  await expect(trace.getByTestId("demo-banner")).toHaveCount(0);
  for (const event of summary.items) {
    const item = trace.getByTestId(`trace-event-${event.event_id}`);
    await expect(item.getByText(/^Bước: /)).toBeAttached();
    if (event.tool_name && event.event_type === "tool_call") await expect(item.getByText(/^Công cụ: /)).toBeAttached();
    if (event.event_type === "review_finding") await expect(item.getByText(/^Người đánh giá: /)).toBeAttached();
  }
  await expect(trace.getByText(`Tổng chi phí (USD): ${summary.total_api_cost_usd ?? "Chưa có dữ liệu"}`, { exact: true })).toBeVisible();
  if (summary.truncated) await expect(trace.getByText("Bản tóm tắt đã rút gọn; chưa hiển thị đầy đủ các bước.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("trace-summary-real-http.png") });
});
