import { expect, test, type Locator, type Page, type TestInfo } from "@playwright/test";

import { assertDomGeometry, assertTouchTarget44, createInitialState, installMockApi, loginThroughUi } from "./support/tripMockApi";

const stamp = "2026-12-02T00:00:00Z";
const sessionId = "87db5652-dfb6-4be5-8a30-45663ac0ebab";
const proposalId = "e5541224-93e8-4e36-b4ec-f7bd01353f25";
const intakeRunId = "57608284-34df-4a14-8b6c-ec3b54763049";
const approvalRunId = "40e7c239-6a92-4d66-9acb-6d1cbff0ed9a";
const concurrentRunId = "910e2e20-0263-4e1d-9b24-75b0ed23c00b";
const jobId = "46266e50-445d-498e-91a5-f364b10f7df6";
const deliveryId = "22bc1f25-9464-4f95-a3fb-fda27b0f9803";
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

const interruption = "Xác nhận kế hoạch bị gián đoạn. Chưa tạo bản nháp.";

async function assertCompactAction(button: Locator, label: string, height: number) {
  await assertTouchTarget44(button, label);
  const text = button.getByText(label, { exact: true });
  await expect(text).toBeVisible();
  const { surfaceHeight, clipped } = await text.evaluate((element) => ({
    surfaceHeight: element.parentElement?.getBoundingClientRect().height,
    clipped: element.scrollWidth > element.clientWidth
  }));
  expect(surfaceHeight, `${label} visual height`).toBe(height);
  expect(clipped, `${label} fits on one line`).toBe(false);
}

async function verifyPlanningJourney(page: Page, testInfo: TestInfo, interruptApproval: boolean) {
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
  const acknowledgement = interruptApproval ? "Mình sẽ tạo kế hoạch nháp trong nền." : "Đã bắt đầu tạo kế hoạch nháp.";
  const concurrentQuestion = "Nhà ga Đà Lạt hoàn thành khi nào?";
  const concurrentAnswer = "Nhà ga hoàn thành năm 1938.";
  const completion = "Kế hoạch đã được tạo.";
  const cards = [card, { ...card, trip_id: deletedTripId, is_deleted: true }];
  let phase: "planning" | "ready" | "delivering" | "completed" = "planning";
  const settled = () => phase === "delivering" || phase === "completed";
  const job = () => ({
    job_id: jobId, agent_session_id: sessionId, proposal_id: proposalId, status: phase === "completed" ? "completed" : "running",
    plan_count: 2, completed_count: settled() ? 2 : phase === "ready" ? 1 : 0, failed_count: 0,
    created_at: stamp, updated_at: stamp,
    result_message_id: phase === "completed" ? deliveryId : null,
    summary_answer: phase === "completed" ? completion : null,
    created_plans: settled() ? cards : phase === "ready" ? [card] : [],
    items: [
      { plan_index: 1, destination_id: "da-lat", destination_name: "Đà Lạt", title: trip.title, status: phase === "planning" ? "planning_itinerary" : "completed", card: phase === "planning" ? null : card },
      { plan_index: 2, destination_id: "da-lat", destination_name: "Đà Lạt", title: "Kế hoạch thứ hai", status: settled() ? "completed" : "reviewing_itinerary" },
    ],
  });
  const addMessage = (id: string, answer: string, fields: Record<string, unknown>) => {
    if (!messages.some((message) => message.message_id === id)) messages.push({
      message_id: id, run_id: id, agent_session_id: sessionId, role: "assistant", created_at: stamp,
      content: answer, citations_json: [], metadata_json: { request_intent: "auto", ...fields }, ...fields
    });
  };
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
  await page.route("**/api/narration/sessions/*/plan-jobs", async (route) => {
    if (phase === "completed") addMessage(deliveryId, completion, { background_plan_delivery: true, plan_job_id: jobId, created_plans: cards });
    const snapshot = job();
    const interrupted = { ...snapshot, status: "cancelled", summary_answer: interruption,
      items: snapshot.items.map((item) => ({ ...item, status: "cancelled", card: null })) };
    const cancelledByUser = { ...interrupted, job_id: deliveryId, summary_answer: null };
    const items = interruptApproval ? [interrupted, cancelledByUser] : [snapshot];
    await route.fulfill({ json: { items: submitted.some((turn) => turn.action === "approve_plan") ? items : [] } });
  });
  await page.route(`**/api/narration/plan-jobs/${jobId}`, async (route) => {
    if (phase === "completed") addMessage(deliveryId, completion, { background_plan_delivery: true, plan_job_id: jobId, created_plans: cards });
    await route.fulfill({ json: job() });
  });
  await page.route("**/api/narration/runs**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === "POST") {
      const body: Record<string, unknown> = request.postDataJSON();
      submitted.push(body);
      const approved = body.action === "approve_plan";
      if (approved) {
        const fields = { plan_job: job(), plan_proposal: { ...proposal, status: "approved" } };
        addMessage(approvalRunId, acknowledgement, { plan_job_id: jobId, plan_proposal: fields.plan_proposal });
        if (interruptApproval) {
          const proposalMessage = messages.find((message) => message.message_id === intakeRunId);
          if (proposalMessage) proposalMessage.plan_proposal = fields.plan_proposal;
          await route.fulfill({ status: 202, json: { run_id: approvalRunId, destination_id: "da-lat", status: "failed", result: null } });
          return;
        }
        await route.fulfill({ status: 202, json: { run_id: approvalRunId, status: "completed", ...fields, result: result(approvalRunId, acknowledgement, fields) } });
        return;
      }
      await route.fulfill({ status: 202, json: {
        run_id: body.question === concurrentQuestion ? concurrentRunId : intakeRunId, destination_id: "da-lat", status: "running",
        current_stage: "resolving",
        progress: [], result: null
      } });
      return;
    }
    const concurrent = path.endsWith(concurrentRunId);
    const runId = concurrent ? concurrentRunId : intakeRunId;
    const fields = concurrent ? {} : { plan_proposal: proposal };
    const answer = concurrent ? concurrentAnswer : summary;
    addMessage(runId, answer, fields);
    await route.fulfill({ json: {
      run_id: runId, destination_id: "da-lat", status: "completed", current_stage: "responding",
      progress: [{ stage: "responding" }], result: result(runId, answer, fields)
    } });
  });

  const saveState = async (name: string) => {
    await page.evaluate(async () => { await document.fonts.ready; });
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
  const cancel = page.getByRole("button", { name: "Huỷ", exact: true });
  await expect(approve).toHaveAttribute("data-testid", `chat-plan-approve-${proposalId}`);
  await expect(cancel).toHaveAttribute("data-testid", `chat-plan-cancel-${proposalId}`);
  await expect(page.getByText(summary, { exact: true })).toBeVisible();
  await expect(page.getByTestId(`chat-plan-card-${trip.trip_id}`)).toHaveCount(0);
  await page.evaluate(async () => { await document.fonts.ready; });
  await assertCompactAction(approve, "Đồng ý tạo kế hoạch", 36);
  await assertCompactAction(cancel, "Huỷ", 36);
  const [approveBox, cancelBox] = await Promise.all([approve.boundingBox(), cancel.boundingBox()]);
  expect(approveBox).not.toBeNull();
  expect(cancelBox).not.toBeNull();
  if (approveBox && cancelBox) {
    expect(Math.abs(approveBox.y - cancelBox.y), "Proposal actions share one row").toBeLessThanOrEqual(4);
    expect(approveBox.x + approveBox.width, "Proposal actions do not overlap").toBeLessThanOrEqual(cancelBox.x);
  }
  if (!interruptApproval) await saveState("01-proposal");

  await approve.tap();
  await expect.poll(() => submitted[1]).toEqual(expect.objectContaining({ action: "approve_plan", proposal_id: proposalId, intent: "auto" }));
  const progress = page.getByTestId("chat-plan-bg-progress");
  if (interruptApproval) {
    await expect(page.getByText(/Chưa kết nối được dịch vụ trả lời/)).toBeVisible();
    await page.getByRole("button", { name: "Quay lại", exact: true }).tap();
    await page.getByRole("button", { name: /Lập kế hoạch/ }).tap();
    await expect(page.getByText(acknowledgement, { exact: true })).toBeVisible();
    await expect(progress.getByText(interruption, { exact: true })).toBeVisible();
    await expect(progress.getByTestId("chat-plan-bg-cancel")).toHaveCount(0);
    await expect(page.getByTestId(/^chat-plan-card-/)).toHaveCount(0);
    await composer.fill(concurrentQuestion);
    await expect(page.getByTestId("narration-send")).toBeEnabled();
    const dismiss = progress.getByRole("button", { name: "Đóng", exact: true });
    await assertCompactAction(dismiss, "Đóng", 30);
    await saveState("06-approval-interrupted-reopen");
    await dismiss.tap();
    await expect(progress).toHaveCount(0);
    await page.getByTestId("narration-send").tap();
    await expect(page.getByText(concurrentAnswer)).toBeVisible();
    expect(submitted.filter((turn) => turn.action === "approve_plan")).toHaveLength(1);
    expect(tripReads).toEqual([]);
    return;
  }
  await expect(progress).toBeVisible();
  await expect(approve).toBeDisabled();
  await expect(cancel).toBeDisabled();
  const backgroundCancel = progress.getByTestId("chat-plan-bg-cancel");
  await expect(backgroundCancel).toHaveAccessibleName("Huỷ tạo kế hoạch");
  await assertCompactAction(backgroundCancel, "Huỷ", 30);
  await composer.fill(concurrentQuestion);
  await expect(page.getByTestId("narration-send")).toBeEnabled();
  await saveState("02-background-composer");
  await page.getByTestId("narration-send").tap();
  await expect(page.getByText(concurrentAnswer)).toBeVisible();
  phase = "ready";
  const earlyOpen = page.getByTestId(`chat-plan-bg-open-${trip.trip_id}`);
  await expect(earlyOpen).toHaveAccessibleName("Mở kế hoạch");
  await assertCompactAction(earlyOpen, "Mở", 30);
  await saveState("03-early-draft");
  await earlyOpen.tap();
  const itinerary = page.getByTestId("itinerary-result-screen").filter({ visible: true });
  await expect(itinerary).toBeVisible();
  expect(tripReads).toContain(`/api/trips/${trip.trip_id}`);
  await itinerary.getByRole("button", { name: "Quay lại", exact: true }).tap();
  await expect(progress).toBeVisible();
  phase = "delivering";
  await expect(progress.getByText("Đang lưu kết quả")).toBeVisible();
  await expect(progress.getByTestId("chat-plan-bg-cancel")).toHaveCount(0);
  await saveState("03b-saving-result");
  phase = "completed";
  const board = page.getByTestId(`chat-plan-card-${trip.trip_id}`);
  await expect(progress).toHaveCount(0);
  await expect(board).toHaveCount(1);
  await expect(board).toHaveAccessibleName(/Mở kế hoạch/);
  await expect(board.getByText("Nháp", { exact: true })).toBeVisible();
  await expect(page.getByTestId(`chat-plan-card-${deletedTripId}`)).toBeDisabled();
  await expect(page.getByText("Kế hoạch đã bị xoá", { exact: true })).toBeVisible();
  await expect(page.getByRole("checkbox")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Đổi tên/ })).toHaveCount(0);
  await saveState("04-boards");
  await board.tap();
  await expect(itinerary).toBeVisible();
  expect(tripReads).toContain(`/api/trips/${trip.trip_id}`);
  await saveState("05-draft-itinerary");
  await itinerary.getByRole("button", { name: "Quay lại", exact: true }).tap();
  await expect(board).toBeVisible();
  expect(submitted).toHaveLength(3);
}

test("Sessions chat approves a plan, shows progress, opens the draft and returns to chat", async ({ page }, testInfo) => {
  await verifyPlanningJourney(page, testInfo, false);
});

test("Sessions chat reopens an interrupted approval without replaying it", async ({ page }, testInfo) => {
  await verifyPlanningJourney(page, testInfo, true);
});
