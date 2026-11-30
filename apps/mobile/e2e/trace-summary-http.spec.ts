import type { Page } from "@playwright/test";
import { test, expect } from "./trace-summary-http.fixture";
import { createTourGuideApi, type TraceSummaryResponse } from "../src/api/client/tourGuideApi";

test.skip(process.env.TRACE_E2E_HTTP !== "1", "Opt-in isolated PostgreSQL HTTP evidence; do not overlap schema-reset suites");

type PreparedTrip = { trip_id: string; run_id: string; destination_id: string; empty: boolean };

test.beforeEach(async ({ page, traceApi }) => {
  // Transport forwarding only: every response comes from the real production router/service.
  await page.route("**/api/**", (route) => {
    const source = new URL(route.request().url());
    return route.continue({ url: traceApi + source.pathname + source.search });
  });
});

async function openItinerary(page: Page, trip: PreparedTrip) {
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByTestId("email-input").fill("traveler@example.test");
  await page.getByTestId("password-input").fill("synthetic-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByTestId("bottom-tab-plan").last().click();
  await page.getByTestId(`plan-card-${trip.trip_id}`).click();
  await expect(page.getByTestId("itinerary-result-screen").last()).toBeVisible();
}

function summaryResponse(page: Page) {
  return page.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/trips/trace-summary" && response.request().method() === "GET"
  );
}

for (const destinationId of ["da-lat", "nha-trang"]) {
  test(`${destinationId}: login → Plans → Itinerary → real stored trace, cache/fallback/retry/reviewer`, async ({ page, traceApi }, testInfo) => {
    const fixtures = await (await page.request.get(traceApi + "/__test__/fixtures")).json();
    expect(fixtures.database).toBe("isolated_postgresql");
    expect(fixtures.events).toBe("synthetic_recorded");
    const trip: PreparedTrip = fixtures.trips.find((item: PreparedTrip) => item.destination_id === destinationId && !item.empty);
    expect(trip).toBeDefined();
    const pageErrors: string[] = [];
    page.on("pageerror", (error) => pageErrors.push(error.name));
    await openItinerary(page, trip);
    const pending = summaryResponse(page);
    await page.getByRole("button", { name: "Tiến trình xử lý", exact: true }).click();
    const response = await pending;
    expect(response.status()).toBe(200);
    const query = new URL(response.url()).searchParams;
    expect(query.get("trip_id")).toBe(trip.trip_id);
    expect(query.get("destination_id")).toBe(destinationId);
    expect(query.has("technical")).toBe(false);
    const summary: TraceSummaryResponse = await response.json();
    expect(summary.destination_id).toBe(destinationId);
    expect(summary.trip_id).toBe(trip.trip_id);
    expect(summary.items).toHaveLength(5);
    expect(summary.items.every((item) => item.run_id === trip.run_id && item.trip_id === trip.trip_id)).toBe(true);
    expect(summary.items).toEqual(expect.arrayContaining([
      expect.objectContaining({ event_type: "model_call", status: "error", code: "timeout", attempt: 1 }),
      expect.objectContaining({ event_type: "model_call", status: "success", attempt: 2, retry_count: 1, input_tokens: 42, cached_input_tokens: 7, output_tokens: 12 }),
      expect.objectContaining({ tool_name: "get_weather_forecast", data_status: "cached", fallback_used: true }),
      expect.objectContaining({ event_type: "review_finding", node: "safety_reviewer", round: 1, decision: "request_changes", rule: "travel_time_unverified" })
    ]));
    expect(summary.total_api_cost_usd).toBeNull();
    expect(summary.cost_status).toBe("unavailable");
    for (const item of summary.items) {
      for (const key of ["payload", "user_id", "raw_prompt", "approval_token", "latitude", "longitude"]) expect(Object.hasOwn(item, key)).toBe(false);
    }
    const screen = page.getByTestId("trace-summary-screen").last();
    await expect(screen).toBeVisible();
    await expect(screen.getByTestId("demo-banner")).toHaveCount(0);
    for (const text of [
      "Bước: Soạn lịch trình", "Công cụ: Tra cứu thời tiết", "Lỗi: Hết thời gian chờ",
      "Lần thực hiện: 2 · Số lần thử lại: 1", "Dữ liệu: Bộ nhớ đệm", "Phương án dự phòng: Có",
      "Người đánh giá: Đánh giá an toàn", "Kết luận: Cần điều chỉnh", "Quy tắc kiểm tra: travel_time_unverified",
      "Token đầu vào: 42", "Token từ bộ nhớ đệm: 7", "Token đầu ra: 12", "Tổng chi phí (USD): Chưa có dữ liệu"
    ]) await expect(screen.getByText(text, { exact: true }).first()).toBeAttached();
    expect(pageErrors).toEqual([]);
    await page.screenshot({ path: testInfo.outputPath(`trace-http-${destinationId}.png`) });
    await testInfo.attach("redacted-http-correlation", { contentType: "application/json", body: JSON.stringify({
      database: fixtures.database, provenance: fixtures.events, destination_id: destinationId,
      viewport: page.viewportSize(), trip_id: summary.trip_id,
      events: summary.items.map(({ event_id, run_id, event_type, node, status }) => ({ event_id, run_id, event_type, node, status }))
    }) });
  });

  test(`${destinationId}: real empty summary and service-boundary unavailable/session error recover on retry`, async ({ page, traceApi }, testInfo) => {
    const fixtures = await (await page.request.get(traceApi + "/__test__/fixtures")).json();
    const trip: PreparedTrip = fixtures.trips.find((item: PreparedTrip) => item.destination_id === destinationId && item.empty);
    await openItinerary(page, trip);
    const armed = await page.request.post(traceApi + "/__test__/failure", { data: { trip_id: trip.trip_id, status: 503 } });
    expect(armed.ok()).toBe(true);
    const failure = summaryResponse(page);
    await page.getByRole("button", { name: "Tiến trình xử lý", exact: true }).click();
    expect((await failure).status()).toBe(503);
    const screen = page.getByTestId("trace-summary-screen").last();
    await expect(screen.getByText("Chưa tải được tiến trình", { exact: true })).toBeVisible();
    const recovered = summaryResponse(page);
    await screen.getByRole("button", { name: "Thử lại", exact: true }).click();
    expect((await recovered).status()).toBe(200);
    await expect(screen.getByText("Chưa có tiến trình", { exact: true })).toBeVisible();
    expect((await (await recovered).json()).items).toEqual([]);
    const sessionFailure = await page.request.post(traceApi + "/__test__/failure", { data: { trip_id: trip.trip_id, status: 401 } });
    expect(sessionFailure.ok()).toBe(true);
    const expired = summaryResponse(page);
    await screen.getByRole("button", { name: "Thử lại", exact: true }).click();
    expect((await expired).status()).toBe(401);
    await expect(screen.getByText("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", { exact: true })).toBeVisible();
    const retry = summaryResponse(page);
    await screen.getByRole("button", { name: "Thử lại", exact: true }).click();
    expect((await retry).status()).toBe(200);
    await expect(screen.getByText("Chưa có tiến trình", { exact: true })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`trace-http-empty-retry-${destinationId}.png`) });
  });
}

test("real JWT/HTTP summary rejects missing auth, foreign owner, destination and technical escalation", async ({ traceApi, request }) => {
  const fixtures = await (await request.get(traceApi + "/__test__/fixtures")).json();
  const trip: PreparedTrip = fixtures.trips.find((item: PreparedTrip) => !item.empty);
  const unauthenticated = await request.get(traceApi + `/api/trips/trace-summary?destination_id=${trip.destination_id}&trip_id=${trip.trip_id}`);
  expect(unauthenticated.status()).toBe(401);
  expect(await unauthenticated.json()).toMatchObject({ path: "/api/trips/trace-summary", timestamp: expect.any(String), detail: expect.any(String) });
  let access: string | undefined;
  const api = createTourGuideApi({ baseUrl: traceApi, getAccessToken: () => access });
  access = (await api.login({ email: "traveler@example.test", password: "synthetic-password-123" })).access_token;
  if (!api.getTraceSummary) throw new Error("Trace summary generated-client wrapper is required");
  const selection = { trip_id: trip.trip_id, run_id: trip.run_id, destination_id: trip.destination_id };
  const summary = await api.getTraceSummary(selection);
  expect(summary.items).toHaveLength(5);
  expect((await api.getTraceSummary({ run_id: trip.run_id, destination_id: trip.destination_id })).items).toHaveLength(5);
  await expect(api.getTraceSummary({ ...selection, technical: true })).rejects.toMatchObject({ status: 403 });
  await expect(api.getTraceSummary({ ...selection, destination_id: trip.destination_id === "da-lat" ? "nha-trang" : "da-lat" })).rejects.toMatchObject({ status: 404 });
  access = (await api.login({ email: "other@example.test", password: "synthetic-password-123" })).access_token;
  await expect(api.getTraceSummary(selection)).rejects.toMatchObject({ status: 404 });
  await expect(api.getTraceSummary({ run_id: trip.run_id, destination_id: trip.destination_id })).rejects.toMatchObject({ status: 404 });
});
