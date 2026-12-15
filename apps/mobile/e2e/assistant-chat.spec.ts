import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { expect, test, type APIRequestContext, type Page, type Response, type TestInfo } from "@playwright/test";

const syntheticPassword = "SyntheticBrowser2026!";
const answer = "A deterministic travel assistant reply.";
const firstQuestion = "Tôi thích đi tàu hỏa.";
const secondQuestion = "Tôi ưu tiên phương tiện nào?";
const retryQuestion = "Gợi ý khi đi vào mùa mưa?";

function requireSetting(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} to run assistant chat against the isolated verification stack.`);
  return value;
}

async function login(page: Page, request: APIRequestContext) {
  const api = requireSetting("ASSISTANT_E2E_API_URL");
  const email = `assistant-${randomUUID()}@example.test`;
  const registered = await request.post(`${api}/api/auth/register`, {
    data: { email, password: syntheticPassword, display_name: "Khách kiểm thử", locale: "vi" },
  });
  expect(registered.status()).toBe(201);
  const auth = { Authorization: `Bearer ${(await registered.json()).access_token}` };
  await page.goto("/");
  await loginThroughUi(page, email);
  return { api, auth, email };
}

async function loginThroughUi(page: Page, email: string) {
  const entry = page.getByRole("button", { name: "Đã có tài khoản? Đăng nhập", exact: true });
  await expect(entry.or(page.getByTestId("email-input"))).toBeVisible();
  if (await entry.isVisible()) await entry.tap();
  await page.getByTestId("email-input").fill(email);
  await page.getByTestId("password-input").fill(syntheticPassword);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByTestId("home-quick-assistant")).toBeVisible();
}

function diagnostics(page: Page) {
  const errors: { text: string; url: string }[] = [];
  page.on("pageerror", (error) => errors.push({ text: error.message, url: "" }));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push({ text: message.text(), url: message.location().url });
  });
  return errors;
}

async function assertLayout(page: Page) {
  const viewport = page.viewportSize();
  expect(viewport).not.toBeNull();
  const metrics = await page.evaluate(() => ({
    horizontalOverflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
    brokenImages: Array.from(document.images).filter((image) => image.complete && image.naturalWidth === 0).length,
  }));
  expect(metrics.horizontalOverflow).toBeLessThanOrEqual(1);
  expect(metrics.brokenImages).toBe(0);
  for (const id of ["assistant-chat-composer", "assistant-chat-input", "assistant-chat-send"]) {
    const control = page.getByTestId(id).filter({ visible: true });
    if ((await control.count()) === 0) continue;
    const bounds = await control.boundingBox();
    expect(bounds).not.toBeNull();
    if (!bounds || !viewport) throw new Error("Unable to measure the chat controls.");
    expect(bounds.x).toBeGreaterThanOrEqual(-1);
    expect(bounds.y).toBeGreaterThanOrEqual(-1);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(viewport.width + 1);
    expect(bounds.y + bounds.height).toBeLessThanOrEqual(viewport.height + 1);
  }
  await expect(page.getByText(/\[object Object\]|^(undefined|null|NaN)$/)).toHaveCount(0);
}

async function capture(page: Page, info: TestInfo, state: string) {
  const directory = process.env.ASSISTANT_E2E_SCREENSHOTS;
  const size = page.viewportSize();
  const file = `${state}-${info.project.name}-${size?.width}x${size?.height}.png`;
  if (directory) await mkdir(directory, { recursive: true });
  await page.screenshot({ path: directory ? join(directory, file) : info.outputPath(file), scale: "css" });
}

function waitForTurn(page: Page): Promise<Response> {
  return page.waitForResponse((response) =>
    response.request().method() === "POST" && /\/api\/assistant-chat\/sessions\/[^/]+\/messages$/.test(response.url()),
  );
}

async function modelControl(request: APIRequestContext, action: "hold" | "release" | "fail") {
  expect((await request.post(`${requireSetting("ASSISTANT_E2E_MODEL_CONTROL_URL")}/${action}`)).status()).toBe(204);
}

test("Home and Sessions drive durable multi-turn assistant chat, archive, restore, and retry", async ({ page, request }, info) => {
  test.setTimeout(90_000);
  const errors = diagnostics(page);
  const { api, auth, email } = await login(page, request);
  await page.getByTestId("home-quick-assistant").tap();
  const input = page.getByTestId("assistant-chat-input");
  const send = page.getByTestId("assistant-chat-send");
  await expect(page.getByText("Chào bạn!", { exact: true })).toBeVisible();
  await expect(input).toHaveAccessibleName("Tin nhắn cho trợ lý");
  await expect(input).toHaveAttribute("maxlength", "2000");
  await expect(send).toBeDisabled();
  await expect(page.getByRole("button", { name: /Ghi âm|Nhập bằng giọng nói/i })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Câu hỏi về địa điểm" })).toHaveCount(0);
  await assertLayout(page);
  await capture(page, info, "01-welcome");

  await modelControl(request, "hold");
  await input.fill(firstQuestion);
  const firstTurn = waitForTurn(page);
  try {
    await send.tap();
    await expect(page.getByText("Đang soạn câu trả lời…", { exact: true })).toBeVisible();
  } finally {
    await modelControl(request, "release");
  }
  const first = await firstTurn;
  expect(first.status()).toBe(201);
  const sessionId = (await first.json()).user_message.agent_session_id;
  await expect(page.getByText(answer, { exact: true })).toBeVisible();
  await input.fill(secondQuestion);
  const secondTurn = waitForTurn(page);
  await send.tap();
  expect((await secondTurn).status()).toBe(201);
  const transcript = page.getByTestId("assistant-chat-transcript");
  await expect(transcript.getByText(firstQuestion, { exact: true })).toBeVisible();
  await expect(transcript.getByText(secondQuestion, { exact: true })).toBeVisible();
  await expect(transcript.getByText(answer, { exact: true })).toHaveCount(2);
  await expect(page.getByRole("button", { name: /Xem nguồn|Chọn địa điểm|Tạo kế hoạch/ })).toHaveCount(0);
  await assertLayout(page);
  await capture(page, info, "03-conversation");

  await page.reload();
  await loginThroughUi(page, email);
  await page.getByTestId("bottom-tab-sessions").tap();
  await expect(page.getByText("Trợ lý AI", { exact: true })).toBeVisible();
  await page.getByText("Trợ lý AI", { exact: true }).tap();
  await expect(transcript.getByText(firstQuestion, { exact: true })).toBeVisible();
  await expect(transcript.getByText(secondQuestion, { exact: true })).toBeVisible();
  await expect(transcript.getByText(answer, { exact: true })).toHaveCount(2);

  await page.getByLabel("Quay lại", { exact: true }).tap();
  const sessionUrl = `${api}/api/agent-sessions/${sessionId}`;
  const archived = await request.patch(sessionUrl, { headers: auth, data: { status: "archived" } });
  expect(archived.status()).toBe(200);
  expect((await archived.json()).status).toBe("archived");
  await page.reload();
  await loginThroughUi(page, email);
  await page.getByTestId("bottom-tab-sessions").tap();
  await page.getByText("Đã lưu trữ", { exact: true }).tap();
  await page.getByText("Trợ lý AI", { exact: true }).tap();
  await expect(page.getByTestId("assistant-chat-restore")).toBeVisible();
  await expect(input).toHaveCount(0);
  await assertLayout(page);
  await capture(page, info, "04-archived");
  const restored = page.waitForResponse((response) => response.url() === sessionUrl && response.request().method() === "PATCH");
  await page.getByTestId("assistant-chat-restore").tap();
  expect((await (await restored).json()).status).toBe("active");
  await expect(input).toBeVisible();

  await modelControl(request, "fail");
  const failedTurn = waitForTurn(page);
  await input.fill(retryQuestion);
  await send.tap();
  const failed = await failedTurn;
  expect(failed.status()).toBe(503);
  await expect(page.getByTestId("assistant-chat-retry")).toBeVisible();
  await assertLayout(page);
  await capture(page, info, "05-retry");
  await modelControl(request, "release");
  const retriedTurn = waitForTurn(page);
  await page.getByTestId("assistant-chat-retry").tap();
  const retried = await retriedTurn;
  expect(retried.status()).toBe(201);
  expect(retried.request().postDataJSON()).toEqual(failed.request().postDataJSON());
  await expect(transcript.getByText(answer, { exact: true })).toHaveCount(3);

  await page.getByTestId("assistant-chat-new").tap();
  await expect(page.getByText("Chào bạn!", { exact: true })).toBeVisible();
  await expect(page.getByText(secondQuestion, { exact: true })).toHaveCount(0);
  await page.getByLabel("Quay lại", { exact: true }).tap();
  await expect(page.getByRole("heading", { name: "Hội thoại", exact: true })).toBeVisible();
  await page.getByTestId("sessions-create").tap();
  await expect(page.getByText("Chào bạn!", { exact: true })).toBeVisible();
  await assertLayout(page);
  const expectedBrowserError = /^Failed to load resource: the server responded with a status of 503\b/;
  expect(errors.filter(({ text, url }) => !(url === failed.url() && expectedBrowserError.test(text)))).toEqual([]);
});

test("Assistant chat renders grounded citations and opens a clickable draft plan card", async ({ page, request }, info) => {
  test.setTimeout(90_000);
  const errors = diagnostics(page);
  await login(page, request);
  await page.getByTestId("home-quick-assistant").tap();
  const input = page.getByTestId("assistant-chat-input");
  const send = page.getByTestId("assistant-chat-send");
  const transcript = page.getByTestId("assistant-chat-transcript");
  await expect(page.getByText("Chào bạn!", { exact: true })).toBeVisible();

  await input.fill("Ga Đà Lạt hoàn thành năm nào?");
  const citationTurn = waitForTurn(page);
  await send.tap();
  const citationResponse = await citationTurn;
  expect(citationResponse.status()).toBe(201);
  const citationBody = await citationResponse.json();
  expect(citationBody.assistant_message.citations_json.length).toBeGreaterThan(0);
  await expect(transcript.getByText(/\[1\]/).first()).toBeVisible();

  await input.fill("Lập kế hoạch đi Nha Trang 2 ngày");
  const planTurn = waitForTurn(page);
  await send.tap();
  const planResponse = await planTurn;
  expect(planResponse.status()).toBe(201);
  const planBody = await planResponse.json();
  expect(planBody.assistant_message.created_plans).toHaveLength(1);
  const plan = planBody.assistant_message.created_plans[0];
  const card = page.getByTestId(`chat-plan-card-${plan.trip_id}`);
  await expect(page.getByTestId("assistant-chat-created-plans")).toBeVisible();
  await expect(card).toBeVisible();
  await expect(card).toHaveAccessibleName(/Mở kế hoạch/);
  await card.scrollIntoViewIfNeeded();
  await assertLayout(page);
  await capture(page, info, "02-conversation-citations-and-plan-card");

  await card.tap();
  await expect(page.getByTestId("itinerary-result-screen")).toBeVisible();
  await expect(page.getByTestId("itinerary-back-to-plans")).toBeVisible();
  await assertLayout(page);
  expect(errors).toEqual([]);
});

test("Guide still opens the separate POI NarrationChat screen", async ({ page, request }, info) => {
  const errors = diagnostics(page);
  await login(page, request);
  await page.getByRole("tab", { name: "Cẩm nang", exact: true }).tap();
  await page.getByTestId("guide-card-da-lat:doc:ga-da-lat:vi").tap();
  await page.getByTestId("guide-narrate-button").tap();
  await expect(page.getByTestId("narration-reader")).toBeVisible();
  await page.getByRole("button", { name: /Hỏi thêm về Ga Đà Lạt$/ }).tap();
  await expect(page.getByRole("textbox", { name: "Câu hỏi về địa điểm", exact: true })).toBeVisible();
  await expect(page.getByTestId("assistant-chat-input")).toHaveCount(0);
  await assertLayout(page);
  await capture(page, info, "06-guide-narration");
  expect(errors).toEqual([]);
});
