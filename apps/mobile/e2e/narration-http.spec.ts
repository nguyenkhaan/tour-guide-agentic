import { test, expect } from "./narration-http.fixture";
import { createTourGuideApi } from "../src/api/client/tourGuideApi";
import { writeFile } from "node:fs/promises";

const live = process.env.NARRATION_E2E_LIVE === "1";
test.skip(process.env.NARRATION_E2E_HTTP !== "1" && !live, "Opt-in PostgreSQL HTTP integration suite");

test.beforeEach(async ({ page, narrationApi }) => {
  if (!live) await page.request.post(narrationApi + "/__test__/case", { data: { case: "valid" } });
  // Forward the actual generated-client requests to a real FastAPI process. No response fixtures.
  await page.route("**/api/**", (route) => {
    const source = new URL(route.request().url());
    return route.continue({ url: narrationApi + source.pathname + source.search });
  });
});

async function openAssistant(page: import("@playwright/test").Page) {
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByTestId("email-input").fill("traveler@example.test");
  await page.getByTestId("password-input").fill("synthetic-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByTestId("bottom-tab-sessions").click();
  await page.getByTestId("sessions-create").click();
  await expect(page.getByLabel("Câu hỏi về địa điểm")).toBeVisible();
}

async function submit(page: import("@playwright/test").Page, question: string, status: string) {
  await page.getByLabel("Câu hỏi về địa điểm").fill(question);
  const finished = page.waitForResponse(async (response) => {
    if (response.request().method() !== "GET" || !response.url().includes("/api/narration/runs/")) return false;
    try { return Boolean((await response.json()).result); } catch { return false; }
  }, { timeout: 180_000 });
  await page.getByTestId("narration-send").click();
  const result = (await (await finished).json()).result;
  expect(result.status).toBe(status);
  return result;
}

test("HTTP + PostgreSQL: manual POI, Vietnamese/English, citation link, no-answer and privacy", async ({ page, context, narrationApi }, testInfo) => {
  test.skip(live, "Controlled service-boundary run");
  test.setTimeout(180_000);
  const bodies: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && request.url().endsWith("/api/narration/runs")) bodies.push(request.postData() ?? ""); });
  await openAssistant(page);
  await page.getByRole("button", { name: "Tôi đang ở đây", exact: true }).click();
  await page.getByRole("button", { name: "Không, chọn thủ công", exact: true }).click();
  await page.getByRole("button", { name: "Ga Đà Lạt", exact: true }).click();
  const vi = await submit(page, "Ga Đà Lạt hoàn thành năm nào?", "completed");
  expect(vi.language).toBe("vi");
  await expect(page.getByText(vi.answer, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: `Xem nguồn (${vi.citations.length})`, exact: true }).click();
  const source = page.getByRole("link", { name: `Mở nguồn 1: ${vi.citations[0].section}`, exact: true });
  const opened = context.waitForEvent("page", { timeout: 15_000 });
  await source.click();
  const popup = await opened;
  await expect.poll(() => popup.url().replace(/\/$/, "")).toBe(vi.citations[0].source_url.replace(/\/$/, ""));
  await popup.close();
  await page.getByRole("button", { name: "Đóng nguồn", exact: true }).click();
  const en = await submit(page, "When was Ga Đà Lạt completed?", "completed");
  expect(en.language).toBe("en");
  await expect(page.getByText(en.answer, { exact: true })).toBeVisible();
  await page.request.post(narrationApi + "/__test__/case", { data: { case: "no_answer" } });
  const absent = await submit(page, "An unknown detail about Ga Đà Lạt?", "insufficient_evidence");
  expect(absent.citations).toEqual([]);
  await expect(page.getByText(absent.answer, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Xem nguồn (1)", exact: true })).toHaveCount(2);
  await page.screenshot({ path: testInfo.outputPath("narration-http-no-answer.png") });

  // Synthetic coordinates exist only in browser memory; only a selected POI may enter HTTP.
  const latitude = 10 + 123456 / 1_000_000, longitude = 100 + 654321 / 1_000_000;
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude, longitude });
  await page.getByRole("button", { name: /Đổi ngữ cảnh:/ }).click();
  await page.getByRole("button", { name: "Gợi ý địa điểm gần tôi", exact: true }).click();
  await page.getByRole("button", { name: "Đồng ý dùng vị trí", exact: true }).click();
  const nearby = page.getByRole("button", { name: /^Có phải / }).first();
  await expect(nearby).toBeVisible();
  await nearby.click();
  await page.request.post(narrationApi + "/__test__/case", { data: { case: "valid" } });
  await submit(page, "Ga Đà Lạt hoàn thành năm nào?", "completed");
  const audit = await (await page.request.get(narrationApi + "/__test__/audit")).json();
  const recorded = JSON.stringify({ bodies, audit });
  expect(recorded).not.toContain(String(latitude));
  expect(recorded).not.toContain(String(longitude));
  expect(audit.database).toBe("isolated_postgresql");
  expect(audit.model_input_contains_location).toBe(false);
  expect(audit.access_log_entries).toBeGreaterThan(0);
  expect(audit.access_log_contains_location).toBe(false);
  expect(audit.qdrant_filters.length).toBeGreaterThan(0);
});

test("HTTP faults: Qdrant timeout, Gemini 429, checker failure and user retry", async ({ page, narrationApi }) => {
  test.skip(live, "Controlled service-boundary run");
  test.setTimeout(180_000);
  await openAssistant(page);
  for (const [scenario, status, copy] of [
    ["qdrant_timeout", "provider_unavailable", "Dịch vụ trả lời tạm thời gián đoạn"],
    ["embedding_429", "provider_unavailable", "Dịch vụ trả lời tạm thời gián đoạn"],
    ["model_429", "provider_unavailable", "Dịch vụ trả lời tạm thời gián đoạn"],
    ["checker_failure", "generation_failed", "Chưa tạo được câu trả lời hợp lệ"]
  ]) {
    await page.request.post(narrationApi + "/__test__/case", { data: { case: scenario } });
    const result = await submit(page, "Ga Đà Lạt hoàn thành năm nào?", status);
    expect(result.answer).toBeNull(); expect(result.citations).toEqual([]);
    await expect(page.getByText(new RegExp(copy))).toBeVisible();
    await expect(page.getByLabel("Câu hỏi về địa điểm")).toHaveValue("Ga Đà Lạt hoàn thành năm nào?");
  }
  await page.request.post(narrationApi + "/__test__/case", { data: { case: "valid" } });
  await page.getByRole("button", { name: "Thử lại câu hỏi", exact: true }).click();
  await expect(page.getByText(/Ga Đà Lạt hoàn thành năm 1938/)).toBeVisible();
  for (const scenario of ["foreign_hit", "foreign_citation"]) {
    await page.request.post(narrationApi + "/__test__/case", { data: { case: scenario } });
    const blocked = await submit(page, "Ga Đà Lạt hoàn thành năm nào?", "insufficient_evidence");
    expect(blocked.citations).toEqual([]);
    expect(blocked.answer).not.toContain("1938");
  }
});

test("generated client + real HTTP rejects foreign POI, chunk, owner and job replay", async ({ narrationApi }) => {
  test.skip(live, "Controlled service-boundary run");
  test.setTimeout(180_000);
  let access: string | undefined;
  const api = createTourGuideApi({ baseUrl: narrationApi, getAccessToken: () => access, timeoutMs: 30_000 });
  access = (await api.login({ email: "traveler@example.test", password: "synthetic-password-123" })).access_token;
  const session = await api.createAgentSession({ destination_id: "da-lat" });
  const body = { agent_session_id: session.agent_session_id, destination_id: "da-lat", poi_ids: ["da-lat:poi:002"], question: "When was Ga Đà Lạt completed?", mode: "short" as const, client_turn_id: "synthetic-generated-client-1" };
  await expect(api.startNarrationRun({ ...body, poi_ids: ["nha-trang:poi:005"] })).rejects.toMatchObject({ status: 422 });
  const first = await api.startNarrationRun(body);
  expect((await api.startNarrationRun(body)).run_id).toBe(first.run_id);
  let job = first;
  while (job.status === "running") { await new Promise((done) => setTimeout(done, 100)); job = await api.getNarrationRun(first.run_id, "da-lat"); }
  expect(job.result?.status).toBe("completed");
  await expect(api.getNarrationRun(first.run_id, "nha-trang")).rejects.toMatchObject({ status: 404 });
  access = (await api.login({ email: "other@example.test", password: "synthetic-password-123" })).access_token;
  await expect(api.getNarrationRun(first.run_id, "da-lat")).rejects.toMatchObject({ status: 404 });
  await expect(api.listSessionMessages(session.agent_session_id)).rejects.toMatchObject({ status: 404 });
});

test("LIVE Gemini + Qdrant + generation + checker + PostgreSQL reaches mobile UI", async ({ page, narrationApi }, testInfo) => {
  test.skip(!live, "Opt-in configured external services");
  test.setTimeout(360_000);
  await openAssistant(page);
  const result = await submit(page, "When was Ga Đà Lạt completed?", "completed");
  expect(result.language).toBe("en"); expect(result.citations.length).toBeGreaterThan(0);
  await expect(page.getByText(result.answer, { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("narration-live-answer.png") });
  const vietnamese = await submit(page, "Ga Đà Lạt hoàn thành năm nào?", "completed");
  expect(vietnamese.language).toBe("vi");
  await expect(page.getByText(vietnamese.answer, { exact: true })).toBeVisible();
  const audit = await (await page.request.get(narrationApi + "/__test__/audit")).json();
  expect(audit.mode).toBe("live");
  const evidencePath = testInfo.outputPath("redacted-live-trace.json");
  await writeFile(evidencePath, JSON.stringify({ mode: audit.mode, database: audit.database, results: [{ language: result.language, status: result.status, citations: result.citations.length }, { language: vietnamese.language, status: vietnamese.status, citations: vietnamese.citations.length }], trace: audit.trace.map((event: { run_id: string; destination_id: string; node: string; payload: { status?: string; code?: string } }) => ({ run_id: event.run_id, destination_id: event.destination_id, node: event.node, status: event.payload.status, code: event.payload.code })) }, null, 2));
  await testInfo.attach("redacted-live-trace", { path: evidencePath, contentType: "application/json" });
  expect(audit.trace.filter((event: { run_id: string }) => event.run_id === result.run_id).map((event: { node: string }) => event.node)).toEqual(expect.arrayContaining(["narration_retrieve", "narration_generate", "narration_check"]));
});
