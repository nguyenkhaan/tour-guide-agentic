import { expect, test } from "@playwright/test";
import path from "node:path";

import {
  assertDomGeometry,
  assertTouchTarget44,
  createInitialState,
  installMockApi,
  loginThroughUi
} from "./support/tripMockApi";

const SCREENSHOT_DIR =
  process.env.PIPELINE_SCREENSHOT_DIR ??
  path.resolve(
    __dirname,
    "../../../.pipeline/plan-title-edit/screenshots"
  );

test.describe("plan-title-edit Playwright E2E (Mobile & Tablet)", () => {
  test("verifies inline title editing in PlansList and ItineraryResult, ORS route polyline rendering, and DOM geometry", async ({
    page
  }, testInfo) => {
    const isTablet = testInfo.project.name === "tablet";
    const state = createInitialState();
    await installMockApi(page, state);
    await loginThroughUi(page);

    // Navigate to PlansList via bottom tab
    await page.getByTestId("bottom-tab-plan").last().click();
    const confirmedCard = page.getByTestId("plan-card-trip-confirmed-1");
    await expect(confirmedCard).toBeVisible();
    await expect(confirmedCard.getByText("Nghỉ dưỡng Đà Lạt 2N1Đ")).toBeVisible();

    const listEditBtn = confirmedCard.getByTestId("plan-title-edit-btn-trip-confirmed-1");
    await expect(listEditBtn).toBeVisible();
    await assertTouchTarget44(listEditBtn, "plan-title-edit-btn-trip-confirmed-1");
    await assertDomGeometry(page);

    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: path.join(
        SCREENSHOT_DIR,
        isTablet ? "02-tablet-default-768x1024.png" : "01-mobile-default-390x844.png"
      ),
      fullPage: false
    });

    // Activate inline edit on PlansList without navigating away
    await listEditBtn.click();
    await expect(page.getByTestId("itinerary-result-screen")).toHaveCount(0);
    const listInput = confirmedCard.getByTestId("plan-title-input-trip-confirmed-1");
    const listSaveBtn = confirmedCard.getByTestId("plan-title-save-btn-trip-confirmed-1");
    await expect(listInput).toHaveValue("Nghỉ dưỡng Đà Lạt 2N1Đ");
    await assertTouchTarget44(listSaveBtn, "plan-title-save-btn-trip-confirmed-1");

    // Capture inline editing screenshot (03-interactive-state.png on mobile)
    await listInput.fill("  Đà Lạt mùa hoa  ");
    await assertDomGeometry(page);
    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "03-interactive-state.png"),
        fullPage: false
      });
    }

    // Blank validation keeps edit mode open and shows inline error (04-feedback-state.png on mobile)
    await listInput.fill("   ");
    await listSaveBtn.click();
    await expect(confirmedCard.getByText(/không được để trống/i)).toBeVisible();
    await expect(listInput).toBeVisible();
    expect(state.patchTitleCalls).toHaveLength(0);
    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "04-feedback-state.png"),
        fullPage: false
      });
    }

    // Save valid title in PlansList
    await listInput.fill("  Đà Lạt mùa hoa  ");
    await listSaveBtn.click();
    await expect.poll(() => state.patchTitleCalls.length).toBe(1);
    expect(state.patchTitleCalls[0]).toEqual({
      tripId: "trip-confirmed-1",
      expected_version: 3,
      title: "Đà Lạt mùa hoa"
    });
    await expect(confirmedCard.getByText("Đà Lạt mùa hoa")).toBeVisible();
    await expect(listInput).toHaveCount(0);
    await expect(listEditBtn).toBeVisible();

    // Open ItineraryResultScreen
    await confirmedCard.click();
    const itineraryScreen = page.getByTestId("itinerary-result-screen").last();
    await expect(itineraryScreen).toBeVisible();
    await expect(itineraryScreen.getByText("Đà Lạt mùa hoa")).toBeVisible();
    await expect(itineraryScreen.getByText("Đà Lạt", { exact: true }).first()).toBeVisible();
    await expect.poll(() => state.routePathRequests.length).toBeGreaterThanOrEqual(1);
    expect(state.routePathRequests[0]).toHaveLength(1);

    const detailEditBtn = itineraryScreen.getByTestId("itinerary-title-edit-btn");
    await expect(detailEditBtn).toBeVisible();
    await assertTouchTarget44(detailEditBtn, "itinerary-title-edit-btn");
    await assertDomGeometry(page);

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "05-itinerary-header-normal-390x844.png"),
        fullPage: false
      });
    }

    // Inline edit in ItineraryResultScreen header
    await detailEditBtn.click();
    const detailInput = itineraryScreen.getByTestId("itinerary-title-input");
    const detailSaveBtn = itineraryScreen.getByTestId("itinerary-title-save-btn");
    await expect(detailInput).toHaveValue("Đà Lạt mùa hoa");
    await assertTouchTarget44(detailSaveBtn, "itinerary-title-save-btn");
    await detailInput.fill("Đà Lạt cuối thu");
    await assertDomGeometry(page);

    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: path.join(
        SCREENSHOT_DIR,
        isTablet ? "07-itinerary-header-edit-tablet-768x1024.png" : "06-itinerary-header-edit-390x844.png"
      ),
      fullPage: false
    });

    await detailSaveBtn.click();
    await expect.poll(() => state.patchTitleCalls.length).toBe(2);
    expect(state.patchTitleCalls[1]).toEqual({
      tripId: "trip-confirmed-1",
      expected_version: 4,
      title: "Đà Lạt cuối thu"
    });
    await expect(itineraryScreen.getByText("Đà Lạt cuối thu")).toBeVisible();
    await expect(detailInput).toHaveCount(0);
    await expect(detailEditBtn).toBeVisible();
  });
});
