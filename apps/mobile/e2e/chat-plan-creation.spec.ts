import { expect, test } from "@playwright/test";

import { assertDomGeometry, createInitialState, installMockApi, loginThroughUi } from "./support/tripMockApi";

const stamp = "2026-12-02T00:00:00Z";
const sessionId = "87db5652-dfb6-4be5-8a30-45663ac0ebab";
const proposalId = "e5541224-93e8-4e36-b4ec-f7bd01353f25";
const intakeRunId = "57608284-34df-4a14-8b6c-ec3b54763049";
const approvalRunId = "40e7c239-6a92-4d66-9acb-6d1cbff0ed9a";
const deletedTripId = "82d4b2a0-3624-4fe1-a7f7-5f65885d54e3";
const question = "Lập kế hoạch đi Đà Lạt từ 20/12/2026 đến 22/12/2026 cho 2 người, ngân sách 5 triệu, ở auto";
const summary = "Đà Lạt, 20–22/12/2026, 2 người lớn, 5.000.000 ₫, chỗ ở tự động.";
const proposal = {
  proposal_id: proposalId,
  status: "awaiting_approval",
  plan_count: 1,
  plans: [{
    plan_index: 1, destination_id: "da-lat", destination_name: "Đà Lạt",
    start_date: "2026-12-20", end_date: "2026-12-22", adults: 2,
    budget_total_vnd: 5_000_000, lodging_mode: "auto"
  }]
};

test("Sessions chat approves a plan, shows progress, opens the draft and returns to chat", async ({ page }, testInfo) => {
  const state = createInitialState();
  const trip = state.trips[0];
  trip.title = "Kế hoạch bên hồ";
  trip.status = "draft";
  trip.itinerary_confirmation = "draft";
  const card = {
    trip_id: trip.trip_id, destination_id: "da-lat", title: trip.title,
    start_date: trip.start_date, end_date: trip.end_date, status: "draft",
    itinerary_confirmation: "draft", created_at: trip.created_at, budget_total_vnd: 5_000_000,
    is_deleted: false
  };
  const session = {
    agent_session_id: sessionId, destination_id: "da-lat", kind: "place_qa", trip_id: null,
    status: "active", title: "Lập kế hoạch", created_at: stamp, updated_at: stamp
  };
  const messages: Array<Record<string, unknown>> = [];
  const submitted: Array<Record<string, unknown>> = [];
  const result = (runId: string, answer: string, fields: Record<string, unknown>) => ({
    run_id: runId, destination_id: "da-lat", language: "vi", status: "completed", answer,
    citations: [], poi_ids: [], clarification_options: [], insufficient_evidence: false,
    retryable: false, progress: [{ stage: "responding" }], ...fields
  });
  let finishPlanning: () => void = () => {};
  const planningReleased = new Promise<void>((resolve) => { finishPlanning = resolve; });
  const tripReads: string[] = [];
  await installMockApi(page, state);
  await page.route("**/api/trips/*", async (route) => {
    if (route.request().method() === "GET") tripReads.push(new URL(route.request().url()).pathname);
    await route.fallback();
  });
  await page.route("**/api/agent-sessions**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/messages")) {
      await route.fulfill({ json: { items: messages, has_more: false, next_cursor: null } });
    } else if (route.request().method() === "POST") {
      await route.fulfill({ status: 201, json: session });
    } else if (path.endsWith(sessionId)) {
      await route.fulfill({ json: session });
    } else {
      await route.fulfill({ json: { items: submitted.length ? [session] : [], has_more: false, next_cursor: null } });
    }
  });
  await page.route("**/api/narration/runs**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === "POST") {
      const body: Record<string, unknown> = request.postDataJSON();
      submitted.push(body);
      const approved = body.action === "approve_plan";
      await route.fulfill({ status: 202, json: {
        run_id: approved ? approvalRunId : intakeRunId, destination_id: "da-lat", status: "running",
        current_stage: approved ? "planning_itinerary" : "proposing_plan",
        progress: [], result: null
      } });
      return;
    }
    const runId = path.endsWith(approvalRunId) ? approvalRunId : intakeRunId;
    const approved = runId === approvalRunId;
    if (approved) await planningReleased;
    const fields = approved
      ? { created_plans: [card, { ...card, trip_id: deletedTripId, is_deleted: true }] }
      : { plan_proposal: proposal };
    const answer = approved ? "Kế hoạch đã được tạo." : summary;
    if (!messages.some((message) => message.message_id === runId)) {
      messages.push({
        message_id: runId, agent_session_id: sessionId, role: "assistant", created_at: stamp,
        content: answer, citations_json: [], metadata_json: fields, ...fields
      });
    }
    await route.fulfill({ json: {
      run_id: runId, destination_id: "da-lat", status: "completed", current_stage: "responding",
      progress: [{ stage: "responding" }], result: result(runId, answer, fields)
    } });
  });

  const saveState = async (name: string) => {
    await assertDomGeometry(page);
    const evidence = process.env.PIPELINE_SCREENSHOT_DIR;
    const file = `${name}-${testInfo.project.name}.png`;
    await page.screenshot({ path: evidence ? `${evidence}/${file}` : testInfo.outputPath(file) });
  };

  await loginThroughUi(page);
  await page.getByTestId("bottom-tab-sessions").tap();
  await page.getByTestId("sessions-create").tap();
  const composer = page.getByLabel(/Câu hỏi|Tin nhắn/i);
  await composer.fill(question);
  await page.getByTestId("narration-send").tap();
  await expect.poll(() => submitted[0]).toEqual(expect.objectContaining({ question, intent: "auto", agent_session_id: sessionId }));
  const approve = page.getByRole("button", { name: "Đồng ý tạo kế hoạch", exact: true });
  await expect(approve).toHaveAttribute("data-testid", `chat-plan-approve-${proposalId}`);
  await expect(page.getByRole("button", { name: "Huỷ", exact: true })).toHaveAttribute("data-testid", `chat-plan-cancel-${proposalId}`);
  await expect(page.getByText(summary, { exact: true })).toBeVisible();
  await expect(page.getByTestId(`chat-plan-card-${trip.trip_id}`)).toHaveCount(0);
  await saveState("01-proposal");

  await page.clock.install();
  try {
    await approve.tap();
    await expect.poll(() => submitted[1]).toEqual(expect.objectContaining({ action: "approve_plan", proposal_id: proposalId, intent: "auto" }));
    await expect(page.getByText(/Đang lập lịch trình|Đang tạo kế hoạch/)).toBeVisible();
    await page.clock.fastForward(200_000);
    await expect(page.getByText(/Đang lập lịch trình|Đang tạo kế hoạch/)).toBeVisible();
    await saveState("03-planning");
  } finally {
    finishPlanning();
    await page.clock.runFor(1_000);
  }
  const board = page.getByTestId(`chat-plan-card-${trip.trip_id}`);
  await expect(board).toHaveAccessibleName(/Mở kế hoạch/);
  await expect(board.getByText("Nháp", { exact: true })).toBeVisible();
  await expect(page.getByTestId(`chat-plan-card-${deletedTripId}`)).toBeDisabled();
  await expect(page.getByText("Kế hoạch đã bị xoá", { exact: true })).toBeVisible();
  await expect(page.getByRole("checkbox")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Đổi tên/ })).toHaveCount(0);
  await saveState("02-boards");
  await board.tap();
  const itinerary = page.getByTestId("itinerary-result-screen").filter({ visible: true });
  await expect(itinerary).toBeVisible();
  expect(tripReads).toContain(`/api/trips/${trip.trip_id}`);
  await saveState("04-draft-itinerary");
  await itinerary.getByRole("button", { name: "Quay lại", exact: true }).tap();
  await expect(board).toBeVisible();
  expect(submitted).toHaveLength(2);
});
