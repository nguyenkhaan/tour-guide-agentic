import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { expect, test, type APIRequestContext, type Page, type TestInfo } from "@playwright/test";

const email = process.env.ASSISTANT_E2E_EMAIL ?? "traveler.verify@example.com";
const password = process.env.ASSISTANT_E2E_PASSWORD ?? "VerifyTravel2026!";
const preference = "Tôi bị dị ứng hải sản nặng khi du lịch ở Đà Lạt.";
const tripQuestion = "Cho tôi xem các chuyến đi Đà Lạt của tôi.";

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} for the isolated assistant approvals E2E run.`);
  return value;
}

async function login(page: Page): Promise<{ apiUrl: string; accessToken: string }> {
  await page.goto(required("ASSISTANT_E2E_WEB_URL"));
  const entry = page.getByRole("button", { name: "Đã có tài khoản? Đăng nhập", exact: true });
  await expect(entry.or(page.getByTestId("email-input"))).toBeVisible();
  if (await entry.isVisible()) await entry.tap();
  await page.getByTestId("email-input").fill(email);
  await page.getByTestId("password-input").fill(password);
  const loginResponsePromise = page.waitForResponse(
    (response) => response.request().method() === "POST" && response.url().endsWith("/api/auth/login"),
  );
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).tap();
  const loginResponse = await loginResponsePromise;
  expect(loginResponse.status()).toBe(200);
  const accessToken = (await loginResponse.json()).access_token as string;
  const apiUrl = process.env.ASSISTANT_E2E_API_URL ?? new URL(loginResponse.url()).origin;
  await expect(page.getByTestId("home-quick-assistant")).toBeVisible();
  return { apiUrl, accessToken };
}

async function ensureDalatTrips(request: APIRequestContext, apiUrl: string, accessToken: string) {
  const headers = { Authorization: `Bearer ${accessToken}` };
  const listResponse = await request.get(`${apiUrl}/api/trips?destination_id=da-lat`, { headers });
  expect(listResponse.status()).toBe(200);
  const existing = ((await listResponse.json()).items as unknown[] | undefined)?.length ?? 0;
  for (let index = existing; index < 2; index += 1) {
    const startDay = 20 + index;
    const createResponse = await request.post(`${apiUrl}/api/trips`, {
      headers,
      data: {
        destination_id: "da-lat",
        profile_input: {
          start_date: `2026-12-${startDay}`,
          end_date: `2026-12-${startDay + 1}`,
          travelers: { adults: 2, children: [] },
        },
      },
    });
    expect(createResponse.status()).toBe(201);
  }
}

async function capture(page: Page, info: TestInfo, stage: string) {
  const directory = required("ASSISTANT_E2E_SCREENSHOTS");
  await mkdir(directory, { recursive: true });
  const viewport = page.viewportSize();
  await page.screenshot({
    path: join(directory, `approvals-${info.project.name}-${viewport?.width}x${viewport?.height}-${stage}.png`),
    fullPage: true,
    animations: "disabled",
  });
}

async function audit(page: Page) {
  const viewport = page.viewportSize();
  const metrics = await page.evaluate(() => ({
    viewportWidth: window.innerWidth,
    viewportHeight: window.innerHeight,
    documentWidth: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
    horizontalOverflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
    brokenImages: [...document.images].filter((image) => !image.complete || image.naturalWidth === 0).length,
    visibleTestControls: [...document.querySelectorAll('[data-testid^="assistant-"]')].map((node) => {
      const bounds = node.getBoundingClientRect();
      return { id: node.getAttribute("data-testid"), x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
    }),
  }));
  expect(metrics.viewportWidth).toBe(viewport?.width);
  expect(metrics.viewportHeight).toBe(viewport?.height);
  expect(metrics.horizontalOverflow).toBeLessThanOrEqual(1);
  expect(metrics.brokenImages).toBe(0);
  await expect(page.getByText(/\[object Object\]|^(undefined|null|NaN)$/)).toHaveCount(0);
  return metrics;
}

test("real approval and server-bound trip selection work on mobile and tablet", async ({ page, request }, info) => {
  test.setTimeout(90_000);
  const errors: string[] = [];
  const consoleErrors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  const { apiUrl, accessToken } = await login(page);
  await ensureDalatTrips(request, apiUrl, accessToken);
  await page.getByTestId("home-quick-assistant").tap();

  const input = page.getByTestId("assistant-chat-input");
  const send = page.getByTestId("assistant-chat-send");
  await input.fill(preference);
  const approvalResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && /\/api\/assistant-chat\/sessions\/[^/]+\/messages$/.test(response.url()),
  );
  await send.tap();
  const created = await approvalResponse;
  expect(created.status()).toBe(201);
  const approvalId = (await created.json()).assistant_message.approval_requests[0].approval_id as string;
  const card = page.getByTestId(`assistant-approval-card-${approvalId}`);
  await expect(card).toBeVisible();
  const consent = page.getByTestId(`assistant-approval-sensitive-consent-${approvalId}`);
  await expect(consent).toBeVisible();
  const confirmButton = page.getByTestId(`assistant-approval-confirm-${approvalId}`);
  await expect(confirmButton).toBeDisabled();
  await consent.tap();
  await expect(confirmButton).toBeEnabled();
  const confirmResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith(`/approvals/${approvalId}/confirm`),
  );
  await confirmButton.tap();
  expect((await confirmResponse).status()).toBe(200);
  await expect(card.getByText("Đã xác nhận", { exact: true })).toBeVisible();
  await audit(page);
  await capture(page, info, "memory");

  await input.fill(tripQuestion);
  const lookupResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && /\/api\/assistant-chat\/sessions\/[^/]+\/messages$/.test(response.url()),
  );
  await send.tap();
  expect((await lookupResponse).status()).toBe(201);
  const selection = page.locator('[data-testid^="assistant-trip-selection-"]').last();
  await expect(selection).toBeVisible();
  const item = selection.locator('[data-testid^="assistant-trip-select-"]').first();
  const tripId = (await item.getAttribute("data-testid"))?.replace("assistant-trip-select-", "");
  expect(tripId).toBeTruthy();
  const selectResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && /\/trip-selections\/[^/]+\/select$/.test(response.url()),
  );
  await item.tap();
  expect((await selectResponse).status()).toBe(200);
  await expect(selection.getByText("Đã chọn", { exact: true })).toBeVisible();
  const metrics = await audit(page);
  await capture(page, info, "selection");
  expect(errors).toEqual([]);
  expect(consoleErrors).toEqual([]);
  console.log(JSON.stringify({ viewport: page.viewportSize(), metrics, pageErrors: errors, consoleErrors }));
});
