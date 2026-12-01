import type { Page } from "@playwright/test";
import { test, expect } from "./narration-http.fixture";

test.use({ apiHostModule: "tests.release_http_server", actionTimeout: 20_000 });
test.skip(process.env.NARRATION_E2E_HTTP !== "1" || process.env.NARRATION_E2E_LIVE === "1", "Controlled isolated PostgreSQL HTTP suite");

test.beforeEach(async ({ page, narrationApi }) => {
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "valid" } });
  await page.route("**/api/**", (route) => {
    const source = new URL(route.request().url());
    return route.continue({ url: narrationApi + source.pathname + source.search });
  });
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByTestId("email-input").fill("traveler@example.test");
  await page.getByTestId("password-input").fill("synthetic-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByTestId("home-start-trip")).toBeVisible();
});

async function prepareTrip(page: Page, city: string, day: string) {
  await page.getByTestId("home-start-trip").click();
  await page.getByRole("radio", { name: new RegExp(city, "i") }).click();
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  const [year, month, date] = day.split("-");
  await page.getByLabel("Ngày khởi hành", { exact: true }).fill(`${date}/${month}/${year}`);
  await page.getByLabel("Ngày kết thúc", { exact: true }).fill(`${date}/${month}/${year}`);
  await page.getByLabel("Ngân sách dự kiến").fill("5000000");
  await page.getByRole("button", { name: "Xe ô tô / Taxi", exact: true }).click();
}

async function createTrip(page: Page, city: string, day: string) {
  await prepareTrip(page, city, day);
  const response = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/trips" && r.request().method() === "POST");
  const started = page.waitForResponse((r) => r.url().endsWith("/itinerary/runs") && r.request().method() === "POST");
  const planned = page.waitForResponse(async (r) => {
    if (r.request().method() !== "GET" || !r.url().includes("/itinerary/runs/")) return false;
    return (await r.json()).status !== "running";
  }, { timeout: 180_000 });
  await page.getByTestId("trip-create-ai-btn").click();
  const created = await response;
  expect(created.status()).toBe(201);
  const trip = await created.json();
  expect((await started).status()).toBe(202);
  const result = await (await planned).json();
  expect(result.status).toBe("completed");
  expect(result.result.review_complete).toBe(true);
  await expect(page.getByTestId("itinerary-result-screen").filter({ visible: true })).toBeVisible();
  await expect(page.getByTestId("trip-review-summary").filter({ visible: true })).toBeVisible();
  for (const label of ["Chuyên gia địa phương", "Kiểm tra ngân sách", "Kiểm tra an toàn"]) {
    await expect(page.getByTestId("trip-review-summary").filter({ visible: true }).getByText(label, { exact: true })).toBeVisible();
  }
  return { ...trip, memory_context: result.result.memory_context };
}

async function narrate(page: Page, question: string, language: string) {
  await page.getByLabel("Câu hỏi về địa điểm").fill(question);
  const finished = page.waitForResponse(async (response) => {
    if (response.request().method() !== "GET" || !response.url().includes("/api/narration/runs/")) return false;
    return Boolean((await response.json()).result);
  });
  await page.getByTestId("narration-send").click();
  const result = (await (await finished).json()).result;
  expect(result.status).toBe("completed");
  expect(result.language).toBe(language);
  expect(result.citations.length).toBeGreaterThan(0);
  await expect(page.getByText(result.answer, { exact: true })).toBeVisible();
}

test("six UCs stay linked on one user across both cities, pending resume and confirmed memory", async ({ page, narrationApi }, testInfo) => {
  test.setTimeout(600_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  const tripIds: string[] = [];
  for (const [city, destination] of [["Đà Lạt", "da-lat"], ["Nha Trang", "nha-trang"]]) {
    const trip = await createTrip(page, city, info.trip_date);
    tripIds.push(trip.trip_id);
    expect(trip.destination_id).toBe(destination);
    if (destination === "nha-trang") expect(trip.memory_context.applied_memory_count).toBeGreaterThan(0);

    if (destination === "da-lat") {
      const trace = page.waitForResponse((response) => new URL(response.url()).pathname === `/api/trips/${trip.trip_id}/traces`);
      await page.getByText("Tiến trình xử lý", { exact: true }).filter({ visible: true }).click();
      const traceResponse = await trace;
      expect(traceResponse.status()).toBe(200);
      expect((await traceResponse.json()).items.length).toBeGreaterThan(0);
      await expect(page.getByTestId("trace-summary-screen")).toBeVisible();
      await page.getByRole("button", { name: "Quay lại", exact: true }).click();
    }

    await page.getByTestId("timeline-slot-card").filter({ visible: true }).first().getByTestId(/^slot-card-detail-press-/).click();
    await page.getByTestId("poi-ask-btn").click();
    await narrate(page, "Giới thiệu địa điểm này", "vi");
    await narrate(page, "Tell me about this place", "en");
    await page.getByRole("button", { name: "Quay lại", exact: true }).click();

    await page.getByRole("button", { name: "Báo sự cố", exact: true }).click();
    await page.getByTestId("incident-type-poi_closed").click();
    await page.getByTestId("incident-next-impact").click();
    await page.getByTestId(/^incident-slot-/).first().click();
    const reported = page.waitForResponse((response) => response.url().endsWith("/incident/report"), { timeout: 120_000 });
    await page.getByTestId("incident-next-options").click();
    expect((await reported).status()).toBe(200);
    const option = page.getByTestId(/^incident-option-/).first();
    await expect(option).toBeVisible({ timeout: 120_000 });
    const optionId = await option.getAttribute("data-testid");
    await page.getByRole("button", { name: "Tiếp tục sau", exact: true }).click();
    await page.getByRole("button", { name: "Báo sự cố", exact: true }).click();
    await expect(page.getByTestId(optionId!)).toBeVisible();
    await page.getByTestId(optionId!).click();
    await page.getByTestId("incident-next-confirm").click();
    await page.getByTestId("incident-confirm").click();
    await expect(page.getByTestId("incident-done")).toBeVisible();
    await page.getByRole("button", { name: "Quay lại lịch trình", exact: true }).last().click();

    if (destination === "da-lat") {
      await page.getByRole("tab", { name: "Hồ sơ", exact: true }).click();
      await page.getByText("Sở thích đã ghi nhớ", { exact: true }).click();
      const before = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
      await page.getByRole("button", { name: "Thêm sở thích", exact: true }).click();
      await page.getByLabel("Sở thích mới").fill("Tôi thích lịch trình nhẹ nhàng");
      await page.getByRole("button", { name: "Xem đề xuất", exact: true }).click();
      await expect(page.getByTestId("memory-suggestion")).toBeVisible();
      expect((await (await page.request.get(narrationApi + "/__test__/release-state")).json()).memory_count).toBe(before.memory_count);
      await page.getByRole("button", { name: "Lưu sở thích", exact: true }).click();
      await page.getByRole("button", { name: "Xác nhận lưu", exact: true }).click();
      await expect(page.getByTestId(/^memory-(?!suggestion|list-screen)/).first()).toBeVisible();
      expect((await (await page.request.get(narrationApi + "/__test__/release-state")).json()).memory_count).toBe(before.memory_count + 1);
      await page.getByRole("button", { name: "Quay lại", exact: true }).click();
    }
    await page.screenshot({ path: testInfo.outputPath(`${destination}-journey.png`) });
    await page.getByRole("tab", { name: "Khám phá", exact: true }).click();
  }
  expect(tripIds[0]).not.toBe(tripIds[1]);
  const state = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  expect(state.trips.filter((trip: { trip_id: string }) => tripIds.includes(trip.trip_id))).toHaveLength(2);
  expect(state.trips.every((trip: { pending_decision: boolean }) => !trip.pending_decision)).toBe(true);

  await page.getByRole("tab", { name: "Kế hoạch", exact: true }).click();
  await page.getByRole("button", { name: "Về danh sách kế hoạch", exact: true }).click();
  for (const tripId of tripIds) await expect(page.getByTestId(`plan-card-${tripId}`)).toBeVisible();
  await page.getByRole("tab", { name: "Hồ sơ", exact: true }).click();
  await page.getByText("Đăng xuất", { exact: true }).click();
  await page.getByTestId("email-input").fill("other@example.test");
  await page.getByTestId("password-input").fill("synthetic-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByTestId("home-start-trip")).toBeVisible();
  await page.getByRole("tab", { name: "Kế hoạch", exact: true }).click();
  await expect(page.getByTestId("plans-empty-state")).toBeVisible();
  for (const tripId of tripIds) await expect(page.getByTestId(`plan-card-${tripId}`)).toHaveCount(0);
  await page.getByRole("tab", { name: "Hồ sơ", exact: true }).click();
  await page.getByText("Sở thích đã ghi nhớ", { exact: true }).click();
  await expect(page.getByText("Chưa ghi nhớ sở thích nào", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Quay lại", exact: true }).click();
  await page.getByText("Tiến trình xử lý (trace)", { exact: true }).click();
  await expect(page.getByText("Chưa có chuyến đi", { exact: true })).toBeVisible();
});

test("companion and guide use real HTTP and PostgreSQL with persisted replies, cancel and provider failure", async ({ page, narrationApi }, testInfo) => {
  test.setTimeout(240_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  await createTrip(page, "Đà Lạt", info.trip_date);
  const before = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  await page.getByTestId("trip-assistant-entry").filter({ visible: true }).click();
  const input = page.getByLabel("Hỏi trợ lý về chuyến đi", { exact: true });
  await expect(input).toBeVisible();
  const terminal = (status: string) => page.waitForResponse(async (response) => {
    if (response.request().method() !== "GET" || !/\/companion\/runs\/[^/]+$/.test(new URL(response.url()).pathname)) return false;
    return (await response.json()).status === status;
  });
  const completed = terminal("completed");
  await input.fill("Tiếp theo tôi đi đâu?");
  await page.getByTestId("companion-send").click();
  const answer = (await (await completed).json()).assistant_message.content;
  await expect(page.getByText(answer, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Quay lại", exact: true }).click();
  const restored = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/companion"));
  await page.getByTestId("trip-assistant-entry").filter({ visible: true }).click();
  const history = await (await restored).json();
  expect(history.session.kind).toBe("trip_companion");
  expect(history.messages.items.filter((message: { role: string }) => message.role === "assistant")).toHaveLength(1);
  await expect(page.getByText(answer, { exact: true })).toBeVisible();

  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "companion_wait" } });
  await input.fill("Đọc lại lịch trình của tôi");
  await page.getByTestId("companion-send").click();
  const cancelled = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/cancel") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Dừng trả lời", exact: true }).click();
  expect((await (await cancelled).json()).status).toBe("cancelled");
  await expect(page.getByText("Đã dừng", { exact: true })).toBeVisible();

  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "companion_timeout" } });
  const failed = terminal("failed");
  await input.fill("Hãy đọc thông tin chuyến đi");
  await page.getByTestId("companion-send").click();
  const failure = await (await failed).json();
  expect(failure.error).toEqual({ code: "provider_unavailable", retryable: true });
  expect(failure.assistant_message).toBeNull();
  await expect(page.getByText("Trợ lý tạm thời gián đoạn. Bạn có thể gửi lại.", { exact: true })).toBeVisible();
  await expect(page.getByText(answer, { exact: true })).toHaveCount(1);
  const after = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  expect(after.trips).toEqual(before.trips);
  expect(after.memory_count).toBe(before.memory_count);
  expect(after.booking_count).toBe(before.booking_count);
  await page.getByRole("button", { name: "Quay lại", exact: true }).click();

  const listed = page.waitForResponse((response) => /\/api\/destinations\/[^/]+\/guide$/.test(new URL(response.url()).pathname) && response.status() === 200);
  await page.getByRole("tab", { name: "Cẩm nang", exact: true }).click();
  expect((await (await listed).json()).items.length).toBeGreaterThan(0);
  const detail = page.waitForResponse((response) => /\/api\/destinations\/[^/]+\/guide\/[^/]+$/.test(new URL(response.url()).pathname));
  await page.getByTestId(/^guide-card-/).filter({ visible: true }).first().click();
  const response = await detail;
  expect(response.status()).toBe(200);
  const entry = await response.json();
  expect(entry.sections.length).toBeGreaterThan(0);
  expect(entry.sources.length).toBeGreaterThan(0);
  await expect(page.getByTestId("guide-detail-screen")).toBeVisible();
  await expect(page.getByText(entry.title, { exact: true }).filter({ visible: true }).first()).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("companion-guide-real-http.png") });
});

test("database outage reaches memory UI without fake success, then recovers on retry", async ({ page, narrationApi }) => {
  await page.getByTestId("bottom-tab-profile").click();
  await page.getByRole("heading", { name: "Tài khoản", exact: true }).waitFor();
  await expect(page.getByText("Sở thích đã ghi nhớ", { exact: true })).toBeVisible();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "database_unavailable" } });
  await page.getByText("Sở thích đã ghi nhớ", { exact: true }).click();
  await expect(page.getByText("Chưa tải được sở thích", { exact: true })).toBeVisible();
  await expect(page.getByText("Chưa ghi nhớ sở thích nào", { exact: true })).toHaveCount(0);
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "valid" } });
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByTestId("memory-list-screen")).toBeVisible();
  await expect(page.getByText("Chưa tải được sở thích", { exact: true })).toHaveCount(0);
});

test("model timeout keeps the trip without a phantom itinerary and retry reuses it", async ({ page, narrationApi }) => {
  test.setTimeout(180_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  const before = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "model_timeout" } });
  await prepareTrip(page, "Đà Lạt", info.trip_date);
  const response = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/trips" && r.request().method() === "POST");
  await page.getByTestId("trip-create-ai-btn").click();
  const created = await response;
  expect(created.status()).toBe(201);
  const trip = await created.json();
  await expect(page.getByText("Chưa tạo được lịch trình", { exact: true })).toBeVisible();
  await expect(page.getByTestId("itinerary-result-screen")).toHaveCount(0);
  const after = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  expect(after.trips).toHaveLength(before.trips.length + 1);
  expect(after.trips.find((item: { trip_id: string }) => item.trip_id === trip.trip_id).has_itinerary).toBe(false);
  expect(after.memory_count).toBe(before.memory_count);
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "valid" } });
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByTestId("itinerary-result-screen")).toBeVisible({ timeout: 120_000 });
  const recovered = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  expect(recovered.trips).toHaveLength(after.trips.length);
  expect(recovered.trips.find((item: { trip_id: string }) => item.trip_id === trip.trip_id).has_itinerary).toBe(true);
});

test("weather failure remains explicitly unavailable in the real itinerary UI", async ({ page, narrationApi }) => {
  test.setTimeout(180_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "weather_unavailable" } });
  await createTrip(page, "Đà Lạt", info.trip_date);
  await expect(page.getByTestId("weather-forecast-card").getByText("Không khả dụng", { exact: true })).toBeVisible();
  await expect(page.getByText(/Dữ liệu thời tiết chưa xác minh/)).toBeVisible();
});

test("routing outage without a fresh cache shows unverified travel instead of invented duration", async ({ page, narrationApi }) => {
  test.setTimeout(180_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "routing_unavailable" } });
  await createTrip(page, "Đà Lạt", info.trip_date);
  await expect(page.getByText("Chưa xác minh di chuyển", { exact: true })).toBeVisible();
  await expect(page.getByTestId("timeline-slot-card")).toHaveCount(2);
});

test("changed booking price needs new approval and restored booking needs separate cancel approval", async ({ page, narrationApi }) => {
  test.setTimeout(180_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  await createTrip(page, "Đà Lạt", info.trip_date);
  await page.getByRole("button", { name: "Đặt chỗ giả lập", exact: true }).click();
  await page.getByRole("button", { name: "Giữ chỗ giả lập", exact: true }).click();
  await expect(page.getByTestId("booking-hold")).toBeVisible();
  const before = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "booking_price_increased" } });
  let approvalCalls = 0;
  let confirmCalls = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/booking/approval")) approvalCalls++;
    if (request.url().endsWith("/booking/confirm")) confirmCalls++;
  });
  await page.getByRole("button", { name: "Xem và xác nhận đặt chỗ", exact: true }).click();
  expect(approvalCalls).toBe(0);
  await page.getByRole("button", { name: "Đồng ý giá và đặt chỗ", exact: true }).click();
  await expect(page.getByText("Giá đã thay đổi; cần xác nhận lại", { exact: true })).toBeVisible();
  expect(confirmCalls).toBe(0);
  expect((await (await page.request.get(narrationApi + "/__test__/release-state")).json()).booking_count).toBe(before.booking_count);
  await page.getByRole("button", { name: "Xem và xác nhận đặt chỗ", exact: true }).click();
  await expect(page.getByText(/Giá: 950.000 VNĐ/)).toBeVisible();
  await page.getByRole("button", { name: "Đồng ý giá và đặt chỗ", exact: true }).click();
  await expect(page.getByText("Đã xác nhận giả lập", { exact: true })).toBeVisible();
  expect(approvalCalls).toBe(2);
  expect(confirmCalls).toBe(1);
  await page.getByRole("button", { name: "Quay lại lịch trình", exact: true }).click();
  await page.getByRole("button", { name: "Đặt chỗ giả lập", exact: true }).click();
  await expect(page.getByText("Đã xác nhận giả lập", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Hủy đặt chỗ giả lập", exact: true }).click();
  expect(approvalCalls).toBe(2);
  await page.getByRole("button", { name: "Đồng ý hủy giả lập", exact: true }).click();
  await expect(page.getByText("Đã hủy giả lập", { exact: true })).toBeVisible();
  expect(approvalCalls).toBe(3);
  const after = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  expect(after.booking_count).toBe(before.booking_count + 1);
  expect(after.confirmed_count).toBe(before.confirmed_count);
});

test("booking outage rolls back hold and a lost confirmation response retries without another effect", async ({ page, narrationApi }) => {
  test.setTimeout(180_000);
  const info = await (await page.request.get(narrationApi + "/__test__/release-info")).json();
  await createTrip(page, "Nha Trang", info.trip_date);
  await page.getByRole("button", { name: "Đặt chỗ giả lập", exact: true }).click();
  await expect(page.getByRole("button", { name: "Giữ chỗ giả lập", exact: true })).toBeVisible();
  const before = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "booking_unavailable" } });
  await page.getByRole("button", { name: "Giữ chỗ giả lập", exact: true }).click();
  await expect(page.getByText(/Chưa giữ được chỗ/)).toBeVisible();
  expect((await (await page.request.get(narrationApi + "/__test__/release-state")).json()).hold_count).toBe(before.hold_count);
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "valid" } });
  await page.getByRole("button", { name: "Giữ chỗ giả lập", exact: true }).click();
  await expect(page.getByTestId("booking-hold")).toBeVisible();
  await page.request.post(narrationApi + "/__test__/release-case", { data: { case: "booking_lost_response" } });
  let approvalCalls = 0;
  page.on("request", (request) => { if (request.url().endsWith("/booking/approval")) approvalCalls++; });
  await page.getByRole("button", { name: "Xem và xác nhận đặt chỗ", exact: true }).click();
  await page.getByRole("button", { name: "Đồng ý giá và đặt chỗ", exact: true }).click();
  await expect(page.getByRole("button", { name: "Thử lại giao dịch", exact: true })).toBeVisible();
  const committed = await (await page.request.get(narrationApi + "/__test__/release-state")).json();
  expect(committed.booking_count).toBe(before.booking_count + 1);
  await page.getByRole("button", { name: "Thử lại giao dịch", exact: true }).click();
  await expect(page.getByText("Đã xác nhận giả lập", { exact: true })).toBeVisible();
  expect(approvalCalls).toBe(1);
  expect((await (await page.request.get(narrationApi + "/__test__/release-state")).json()).booking_count).toBe(committed.booking_count);
});
