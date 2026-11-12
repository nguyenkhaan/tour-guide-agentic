import { test, expect } from "@playwright/test";
import * as path from "path";
import * as fs from "fs";

const SCREENSHOT_DIR = "/home/phamhoangthai/Documents/project/agentic-nhom-41/.pipeline/ps2-1-5-frontend-timeline-map/screenshots";

test.describe("E2E Layout Geometry, Interactions & Visual Verification", () => {
  test.beforeAll(async () => {
    if (!fs.existsSync(SCREENSHOT_DIR)) {
      fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
    }
  });
  test("Desktop 1440x900 Viewport: DOM geometry, no overflow, capture 01-desktop-default", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);

    // 1. Layout Guardrail: Check for horizontal overflow
    const hasOverflow = await page.evaluate(() => {
      return document.documentElement.scrollWidth > document.documentElement.clientWidth;
    });
    expect(hasOverflow, "Page has unintended horizontal scroll overflow on Desktop").toBe(false);

    // 2. Broken image check
    const brokenImages = await page.evaluate(() => {
      return Array.from(document.querySelectorAll("img"))
        .filter((img) => !img.complete || img.naturalWidth === 0)
        .map((img) => img.src);
    });
    expect(brokenImages, "Broken images detected on Desktop").toEqual([]);

    // 3. Verify key elements
    await expect(page.locator("#destinationTitle")).toHaveText("Đà Lạt");
    await expect(page.getByText("Thác Datanla")).toBeVisible();
    await expect(page.getByText("Tổng chi đã biết:")).toBeVisible();

    // 4. Capture screenshot
    const shotPath = path.join(SCREENSHOT_DIR, "01-desktop-default-1440x900.png");
    await page.screenshot({ path: shotPath, fullPage: true });
    expect(fs.existsSync(shotPath)).toBe(true);
  });

  test("Mobile 390x844 Viewport: DOM geometry, no overflow, capture 02-mobile-default", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);

    // 1. Layout Guardrail: Zero horizontal overflow on mobile 390x844
    const hasOverflow = await page.evaluate(() => {
      return document.documentElement.scrollWidth > document.documentElement.clientWidth;
    });
    expect(hasOverflow, "Page has unintended horizontal scroll overflow on Mobile 390x844").toBe(false);

    // 2. Broken image check
    const brokenImages = await page.evaluate(() => {
      return Array.from(document.querySelectorAll("img"))
        .filter((img) => !img.complete || img.naturalWidth === 0)
        .map((img) => img.src);
    });
    expect(brokenImages, "Broken images detected on Mobile").toEqual([]);

    // 3. Capture screenshot
    const shotPath = path.join(SCREENSHOT_DIR, "02-mobile-default-390x844.png");
    await page.screenshot({ path: shotPath, fullPage: true });
    expect(fs.existsSync(shotPath)).toBe(true);
  });

  test("Interactive Mode: Switch to Map View (PLAN-02), select pin, open POI Detail (PLAN-03), capture 03-interactive-or-modal-state", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);

    // Switch to Map tab
    await page.click("#mapTabBtn");
    await page.waitForSelector("#mapCanvas");

    // Attribution footer is visible
    await expect(page.getByText(/OpenStreetMap contributors/)).toBeVisible();
    await expect(page.getByText(/openrouteservice/)).toBeVisible();

    // Select Pin #1
    await page.click('button[aria-label*="Điểm #1"]');

    // Open POI detail modal
    await page.click('button:has-text("Xem chi tiết địa điểm")');
    await page.waitForSelector("#poiModalBackdrop.open");

    // Check modal metadata
    await expect(page.locator("#modalPoiTitleVi")).toHaveText("Thác Datanla");
    await expect(page.locator("#modalLicense")).toHaveText("CC BY-SA 4.0");

    // Capture screenshot of interactive / modal state
    const shotPath = path.join(SCREENSHOT_DIR, "03-interactive-or-modal-state.png");
    await page.screenshot({ path: shotPath, fullPage: true });
    expect(fs.existsSync(shotPath)).toBe(true);

    // Close modal
    await page.click('button[aria-label="Đóng chi tiết địa điểm"]');
    await expect(page.locator("#poiModalBackdrop")).not.toHaveClass(/open/);
  });

  test("Feedback State: Max 4 Rounds Exhausted & Unverified Costs, capture 04-empty-or-error-state", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");

    // Switch to max_rounds_exhausted scenario
    await page.click("#scenarioBtn");
    await page.click('button:has-text("Hết 4 vòng tối ưu")');

    // Verify 4-round exhaustion banner and plain Vietnamese violations
    await expect(
      page.getByText("Đã chạy tối đa 4 vòng tối ưu — Hiển thị phương án tốt nhất kèm vi phạm còn lại")
    ).toBeVisible();
    await expect(page.getByText("Vòng AI: 4/4")).toBeVisible();
    await expect(page.getByText("Ngoài giờ mở cửa")).toBeVisible();
    await expect(page.getByText("Thiếu thời gian di chuyển")).toBeVisible();

    // Also switch to null_prices to verify "Dự toán chưa đầy đủ" badge
    await page.click("#scenarioBtn");
    await page.click('button:has-text("Chi phí chưa xác minh (null)")');

    await expect(
      page.getByText("Dự toán chưa đầy đủ (có khoản chi chưa xác minh giá)")
    ).toBeVisible();
    await expect(page.getByText("Chưa xác minh giá")).toBeVisible();

    // Switch to weather_unavailable to verify weather fallback notice
    await page.click("#scenarioBtn");
    await page.click('button:has-text("Lỗi thời tiết (Weather)")');

    await expect(page.getByText("Không có dự báo thời tiết")).toBeVisible();
    await expect(page.getByText("Dữ liệu thời tiết chưa xác minh")).toBeVisible();
    await expect(
      page.getByText("Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà")
    ).toBeVisible();

    // Capture screenshot of feedback / error state
    const shotPath = path.join(SCREENSHOT_DIR, "04-empty-or-error-state.png");
    await page.screenshot({ path: shotPath, fullPage: true });
    expect(fs.existsSync(shotPath)).toBe(true);
  });
});
