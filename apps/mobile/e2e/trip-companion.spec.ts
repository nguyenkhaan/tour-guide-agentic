import { expect, test, type Page, type Route } from "@playwright/test";

import type { MemoryItem, MemoryProposalResult } from "../src/api/client/memoryApi";
import { memoryProposal, memorySuggestion } from "../tests/fixtures/memorySuggestion";
import { checkVoiceDraft, installVoiceFixture } from "./support/voiceInput";
import { assertDomGeometry, createInitialState, installMockApi, loginThroughUi } from "./support/tripMockApi";

const TRIP = "trip-confirmed-1";
const STAMP = "2026-11-27T03:00:00Z";
const STEPS = ["queued", "compacting", "reading_trip", "checking_weather", "writing"];

type Turn = { runId: string; content: string; hold: boolean; polls: number; cancelled: boolean };

async function installCompanionApi(page: Page, suggestion: MemoryProposalResult | null = null, knowledge = false) {
  const messages: Record<string, unknown>[] = [];
  const turns = new Map<string, Turn>();
  const message = (id: string, role: string, content: string, metadata: Record<string, unknown> = {}) => ({
    message_id: id, agent_session_id: "s1", role, content, citations_json: role === "assistant" && knowledge ? [{ evidence_id: "knowledge:verified-chunk", source_type: "knowledge", section: "Lịch sử Ga Đà Lạt", quote: "Nội dung đã kiểm chứng từ nguồn.", source_url: "https://example.test/history" }] : [], metadata_json: metadata, created_at: STAMP
  });
  const runBody = (turn: Turn, status: string, steps: number) => ({
    run_id: turn.runId,
    trip_id: TRIP,
    destination_id: "da-lat",
    agent_session_id: "s1",
    status,
    steps: STEPS.slice(0, steps).map((stage) => ({ stage, label: null, started_at: STAMP })),
    user_message: message(`u-${turn.runId}`, "user", turn.content, status === "cancelled" ? { run_status: "cancelled" } : {}),
    assistant_message: status === "completed"
      ? message(`a-${turn.runId}`, "assistant", knowledge ? "Kiến thức địa điểm trong chuyến đã được kiểm chứng." : "Tiếp theo là Ga Đà Lạt lúc 13:00.", {
        steps: STEPS.map((stage) => ({ stage, label: null, started_at: STAMP })), duration_ms: 4200, actions: []
      })
      : null,
    actions: [],
    error: null,
    memory_suggestion: status === "completed" ? suggestion : null
  });

  await page.route(`**/api/trips/${TRIP}/companion**`, async (route: Route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: { "access-control-allow-origin": "*", "access-control-allow-methods": "GET,POST,OPTIONS", "access-control-allow-headers": "*" } });
    if (pathname.endsWith("/companion")) return json({ session: null, messages: { items: [...messages].reverse(), has_more: false, next_cursor: null }, active_run: null });
    if (pathname.endsWith("/companion/runs") && request.method() === "POST") {
      const body = request.postDataJSON() as { content: string; client_turn_id: string };
      const turn: Turn = { runId: `run-${turns.size + 1}`, content: body.content, hold: body.content.startsWith("Dừng"), polls: 0, cancelled: false };
      turns.set(turn.runId, turn);
      return json(runBody(turn, "running", 1), 202);
    }
    const cancel = pathname.match(/\/runs\/([^/]+)\/cancel$/);
    if (cancel) {
      const turn = turns.get(cancel[1])!;
      turn.cancelled = true;
      messages.push(message(`u-${turn.runId}`, "user", turn.content, { run_status: "cancelled" }));
      return json(runBody(turn, "cancelled", 3));
    }
    const poll = pathname.match(/\/runs\/([^/]+)$/);
    if (poll) {
      const turn = turns.get(poll[1])!;
      if (turn.cancelled) return json(runBody(turn, "cancelled", 3));
      turn.polls += 1;
      if (turn.hold || turn.polls < 4) return json(runBody(turn, "running", Math.min(STEPS.length, turn.polls + 1)));
      const done = runBody(turn, "completed", STEPS.length);
      messages.push(done.user_message, done.assistant_message!);
      return json(done);
    }
    return json({ detail: "unhandled companion route" }, 404);
  });
}

test.describe("trip companion chat (Mobile & Tablet)", () => {
  test("Hỏi AI opens the companion, shows compact thinking, answers, and stops", async ({ page }) => {
    await installVoiceFixture(page);
    await installMockApi(page, createInitialState());
    await installCompanionApi(page);
    await loginThroughUi(page);

    await page.getByTestId("bottom-tab-plan").last().click();
    await page.getByTestId(`plan-card-${TRIP}`).click();
    await expect(page.getByTestId("itinerary-result-screen").last()).toBeVisible();
    await page.getByTestId("trip-assistant-entry").last().click();

    await expect(page.getByText("Trợ lý hành trình").first()).toBeVisible();
    const suggestion = page.getByRole("button", { name: "Tiếp theo tôi đi đâu?", exact: true });
    await expect(suggestion).toBeVisible();

    await checkVoiceDraft(page, "Hỏi trợ lý về chuyến đi", "companion-send");
    const input = page.getByLabel("Hỏi trợ lý về chuyến đi", { exact: true });
    await input.fill("Tiếp theo tôi đi đâu?");
    await page.getByTestId("companion-send").click();

    const stop = page.getByRole("button", { name: "Dừng trả lời", exact: true });
    await expect(stop).toBeVisible();
    await expect(page.getByText("Đang xem thời tiết…", { exact: true })).toBeVisible();
    const lines = page.getByTestId("thinking-step");
    expect(await lines.count()).toBeLessThanOrEqual(3);
    const fontSize = await lines.last().locator("div[dir]").last().evaluate((node) => parseFloat(getComputedStyle(node).fontSize));
    expect(fontSize).toBeLessThanOrEqual(12);

    await expect(page.getByText("Tiếp theo là Ga Đà Lạt lúc 13:00.", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Đã suy nghĩ 4 giây" })).toBeVisible();
    await expect(page.getByTestId("companion-send")).toBeVisible();

    await input.fill("Dừng giúp tôi câu này");
    await page.getByTestId("companion-send").click();
    await expect(stop).toBeVisible();
    await stop.click();
    await expect(page.getByText("Đã dừng", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Gửi lại", exact: true })).toBeVisible();

    await input.focus();
    const viewport = page.viewportSize()!;
    const composer = await page.getByTestId("companion-composer").last().boundingBox();
    expect(composer).not.toBeNull();
    expect(composer!.y + composer!.height).toBeLessThanOrEqual(viewport.height);
    await assertDomGeometry(page);
  });

  test("UC-07 saves approved preferences and keeps sensitive decisions out of browser storage", async ({ page }) => {
    const normal = memoryProposal();
    const privateMarker = "synthetic-sensitive-uc07";
    const sensitive = memoryProposal({
      proposal_id: "00000000-0000-4000-8000-000000000022",
      kind: "dietary_allergy", sensitivity: "sensitive",
      value: { item: privateMarker, label_vi: privateMarker },
      source: privateMarker, requires_sensitive_consent: true, retention_days: 30
    });
    const tripOnly = memoryProposal({
      ...sensitive, proposal_id: "00000000-0000-4000-8000-000000000023",
      trip_id: TRIP, trip_version: 3, available_actions: ["save", "discard", "trip_only"]
    });
    const constraintId = "00000000-0000-4000-8000-000000000024";
    const saved: MemoryItem = {
      kind: "food_preference", scope: "global", sensitivity: "normal", value: normal.value,
      source: normal.source, memory_id: "00000000-0000-4000-8000-000000000025",
      created_at: normal.created_at, updated_at: normal.created_at, expires_at: normal.proposed_expires_at
    };
    const items: MemoryItem[] = [];
    const decisions: string[] = [];
    let leakedToConsole = false;
    page.on("console", (message) => {
      leakedToConsole ||= [privateMarker, constraintId].some((marker) => message.text().includes(marker));
    });

    await installMockApi(page, createInitialState());
    await installCompanionApi(page, memorySuggestion(normal, sensitive, tripOnly));
    await page.route("**/api/memory**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, json: body });
      if (request.method() === "GET" && path === "/api/memory") {
        return json({ items, has_more: false, next_cursor: null });
      }
      decisions.push(`${request.method()} ${path}`);
      if (request.method() === "POST" && path === `/api/memory/proposals/${normal.proposal_id}/confirm`) {
        expect(request.postDataJSON()).toEqual({ consent_to_sensitive_storage: false });
        items.push(saved);
        return json(saved, 201);
      }
      if (request.method() === "DELETE" && path === `/api/memory/proposals/${sensitive.proposal_id}`) {
        return route.fulfill({ status: 204 });
      }
      if (request.method() === "POST" && path === `/api/memory/proposals/${tripOnly.proposal_id}/apply-to-trip`) {
        expect(request.postDataJSON()).toEqual({ expected_version: 3 });
        return json({
          constraint_id: constraintId, trip_id: TRIP, destination_id: "da-lat",
          storage: "session_only", expires_at: tripOnly.confirmation_expires_at
        });
      }
      return json({ detail: "Unexpected memory request" }, 404);
    });
    await loginThroughUi(page);
    await page.getByTestId("bottom-tab-plan").last().click();
    await page.getByTestId(`plan-card-${TRIP}`).click();
    await page.getByTestId("trip-assistant-entry").last().click();
    await page.getByLabel("Hỏi trợ lý về chuyến đi", { exact: true }).fill("Tôi muốn nêu một sở thích");
    await page.getByTestId("companion-send").click();

    const rows = page.getByTestId("memory-suggestion-row");
    await rows.first().getByRole("button", { name: "Lưu sở thích", exact: true }).click();
    await expect(page.getByText("Đã lưu sở thích cho các lần tư vấn sau.", { exact: true })).toBeVisible();
    const dialog = page.getByTestId("memory-suggestion-dialog");
    const button = (name: string) => dialog.getByRole("button", { name, exact: true });
    await rows.first().getByRole("button", { name: "Lưu sở thích", exact: true }).click();
    await button("Đồng ý lưu").click();
    await expect(dialog.getByText("Lưu thông tin nhạy cảm?")).toBeVisible();
    expect(decisions).toHaveLength(1);
    await button("Quay lại").click();
    await button("Không lưu").click();
    await expect(page.getByText("Đã bỏ qua đề xuất lưu sở thích.", { exact: true })).toBeVisible();
    await rows.first().getByRole("button", { name: "Lưu sở thích", exact: true }).click();
    await button("Chỉ dùng cho chuyến này").click();
    await expect(dialog.getByText("Đã thêm lưu ý tạm để lập hoặc tối ưu lịch trình chuyến này.")).toBeVisible();
    await button("Tiếp tục").click();
    await expect(page.getByText("Đã áp dụng sở thích cho riêng chuyến này.", { exact: true })).toBeVisible();
    expect(decisions).toEqual([
      `POST /api/memory/proposals/${normal.proposal_id}/confirm`,
      `DELETE /api/memory/proposals/${sensitive.proposal_id}`,
      `POST /api/memory/proposals/${tripOnly.proposal_id}/apply-to-trip`
    ]);

    const storage = await page.evaluate(async () => ({
      entries: JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)]),
      databases: await indexedDB.databases(),
      caches: await caches.keys()
    }));
    expect(leakedToConsole).toBe(false);
    expect(storage.entries).not.toContain(privateMarker);
    expect(storage.entries).not.toContain(constraintId);
    expect(storage.databases).toEqual([]);
    expect(storage.caches).toEqual([]);

    await loginThroughUi(page);
    await page.getByTestId("bottom-tab-profile").last().click();
    await page.getByText("Sở thích đã ghi nhớ", { exact: true }).click();
    const list = page.getByTestId("memory-list-screen");
    await expect(list.getByTestId(`memory-${saved.memory_id}`)).toBeVisible();
    await expect(list.getByText(privateMarker, { exact: false })).toHaveCount(0);
    expect(items).toHaveLength(1);
  });
});


test("companion shows verified knowledge sources for a place in the trip", async ({ page }) => {
  await installMockApi(page, createInitialState());
  await installCompanionApi(page, null, true);
  await loginThroughUi(page);
  await page.getByTestId("bottom-tab-plan").last().click();
  await page.getByTestId(`plan-card-${TRIP}`).click();
  await page.getByTestId("trip-assistant-entry").last().click();
  await page.getByLabel("Hỏi trợ lý về chuyến đi", { exact: true }).fill("Lịch sử Ga Đà Lạt trong chuyến?");
  await page.getByTestId("companion-send").click();
  await expect(page.getByText("Kiến thức địa điểm trong chuyến đã được kiểm chứng.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Nguồn: Lịch sử Ga Đà Lạt" }).click();
  await expect(page.getByText("Nội dung đã kiểm chứng từ nguồn.", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "https://example.test/history" })).toBeVisible();
  await assertDomGeometry(page);
});
