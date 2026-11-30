import { expect, test, type Page, type Route } from "@playwright/test";

import { checkVoiceDraft, installVoiceFixture } from "./support/voiceInput";
import { assertDomGeometry, createInitialState, installMockApi, loginThroughUi } from "./support/tripMockApi";

const TRIP = "trip-confirmed-1";
const STAMP = "2026-11-27T03:00:00Z";
const STEPS = ["queued", "compacting", "reading_trip", "checking_weather", "writing"];

type Turn = { runId: string; content: string; hold: boolean; polls: number; cancelled: boolean };

async function installCompanionApi(page: Page) {
  const messages: Record<string, unknown>[] = [];
  const turns = new Map<string, Turn>();
  const message = (id: string, role: string, content: string, metadata: Record<string, unknown> = {}) => ({
    message_id: id, agent_session_id: "s1", role, content, citations_json: [], metadata_json: metadata, created_at: STAMP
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
      ? message(`a-${turn.runId}`, "assistant", "Tiếp theo là Ga Đà Lạt lúc 13:00.", {
        steps: STEPS.map((stage) => ({ stage, label: null, started_at: STAMP })), duration_ms: 4200, actions: []
      })
      : null,
    actions: [],
    error: null,
    memory_suggestion: null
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
});
