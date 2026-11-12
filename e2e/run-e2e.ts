import { chromium } from "playwright";
import * as fs from "fs";
import * as path from "path";

const SCREENSHOT_DIR = "/home/phamhoangthai/Documents/project/agentic-nhom-41/.pipeline/ps2-1-5-frontend-timeline-map/screenshots";
const PORT = 4173;

async function main() {
  console.log("=== Starting Playwright E2E & Layout Verification ===");

  if (!fs.existsSync(SCREENSHOT_DIR)) {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  }

  // 1. Start local web harness server
  const htmlContent = fs.readFileSync("e2e/harness/index.html", "utf-8");
  const server = Bun.serve({
    port: PORT,
    fetch(req) {
      return new Response(htmlContent, {
        headers: { "Content-Type": "text/html; charset=utf-8" }
      });
    }
  });
  console.log(`✓ Local web harness server running at http://localhost:${PORT}`);

  // 2. Launch headless Chromium
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();

  const results: { test: string; status: "PASS" | "FAIL"; details?: string }[] = [];

  try {
    // -------------------------------------------------------------
    // Test 1: Desktop Viewport (1440x900)
    // -------------------------------------------------------------
    console.log("\n-> Running Test 1: Desktop 1440x900 Viewport...");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`http://localhost:${PORT}`);
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);

    // Geometry check 1: Horizontal scroll overflow
    const desktopOverflow = await page.evaluate(() => {
      return document.documentElement.scrollWidth > document.documentElement.clientWidth;
    });
    if (desktopOverflow) {
      throw new Error("Desktop 1440x900 has unintended horizontal scroll overflow!");
    }

    // Geometry check 2: Broken images
    const brokenImagesDesktop = await page.evaluate(() => {
      return Array.from(document.querySelectorAll("img"))
        .filter((img) => !img.complete || img.naturalWidth === 0)
        .map((img) => img.src);
    });
    if (brokenImagesDesktop.length > 0) {
      throw new Error(`Broken images detected on Desktop: ${brokenImagesDesktop.join(", ")}`);
    }

    // Content verification
    const destTitle = await page.textContent("#destinationTitle");
    if (!destTitle?.includes("Đà Lạt")) {
      throw new Error(`Expected destination title to include 'Đà Lạt', got: '${destTitle}'`);
    }

    // Capture 01-desktop-default-1440x900.png
    const shot1 = path.join(SCREENSHOT_DIR, "01-desktop-default-1440x900.png");
    await page.screenshot({ path: shot1, fullPage: true });
    console.log(`✓ Captured: ${shot1} (Size: ${fs.statSync(shot1).size} bytes)`);
    results.push({ test: "01-desktop-default-1440x900", status: "PASS" });

    // -------------------------------------------------------------
    // Test 2: Mobile Viewport (390x844)
    // -------------------------------------------------------------
    console.log("\n-> Running Test 2: Mobile 390x844 Viewport...");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`http://localhost:${PORT}`);
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);

    // Geometry check 1: Horizontal scroll overflow
    const mobileOverflow = await page.evaluate(() => {
      return document.documentElement.scrollWidth > document.documentElement.clientWidth;
    });
    if (mobileOverflow) {
      throw new Error("Mobile 390x844 has unintended horizontal scroll overflow!");
    }

    // Geometry check 2: Broken images
    const brokenImagesMobile = await page.evaluate(() => {
      return Array.from(document.querySelectorAll("img"))
        .filter((img) => !img.complete || img.naturalWidth === 0)
        .map((img) => img.src);
    });
    if (brokenImagesMobile.length > 0) {
      throw new Error(`Broken images detected on Mobile: ${brokenImagesMobile.join(", ")}`);
    }

    // Capture 02-mobile-default-390x844.png
    const shot2 = path.join(SCREENSHOT_DIR, "02-mobile-default-390x844.png");
    await page.screenshot({ path: shot2, fullPage: true });
    console.log(`✓ Captured: ${shot2} (Size: ${fs.statSync(shot2).size} bytes)`);
    results.push({ test: "02-mobile-default-390x844", status: "PASS" });

    // -------------------------------------------------------------
    // Test 3: Interactive Mode (PLAN-02 Map & PLAN-03 POI Detail)
    // -------------------------------------------------------------
    console.log("\n-> Running Test 3: Interactive Map & POI Detail Modal...");
    await page.click("#mapTabBtn");
    await page.waitForSelector("#mapCanvas");

    // Attribution check
    const mapText = await page.textContent(".attribution-footer");
    if (!mapText?.includes("OpenStreetMap") || !mapText?.includes("openrouteservice")) {
      throw new Error(`Attribution footer missing required attribution: '${mapText}'`);
    }

    // Select Pin #1
    await page.click('button[aria-label*="Điểm #1"]');

    // Capture 03-interactive-or-modal-state.png (PLAN-02 Route Map with Pin, Polyline, Stop Card & Attribution)
    const shot3 = path.join(SCREENSHOT_DIR, "03-interactive-or-modal-state.png");
    await page.screenshot({ path: shot3, fullPage: true });
    console.log(`✓ Captured: ${shot3} (Size: ${fs.statSync(shot3).size} bytes)`);
    results.push({ test: "03-interactive-or-modal-state", status: "PASS" });

    // Open detail modal to verify PLAN-03 functionality
    await page.click('button:has-text("Xem chi tiết địa điểm")');
    await page.waitForSelector("#poiModalBackdrop.open");

    // Modal verification
    const modalTitle = await page.textContent("#modalPoiTitleVi");
    if (!modalTitle?.includes("Thác Datanla")) {
      throw new Error(`Modal title unexpected: '${modalTitle}'`);
    }
    const modalLicense = await page.textContent("#modalLicense");
    if (!modalLicense?.includes("CC BY-SA 4.0")) {
      throw new Error(`Modal license unexpected: '${modalLicense}'`);
    }

    // Close modal
    await page.click('button[aria-label="Đóng chi tiết địa điểm"]');
    await page.waitForFunction(() => !document.getElementById("poiModalBackdrop")?.classList.contains("open"));

    // -------------------------------------------------------------
    // Test 4: Feedback / Error State (4-Round Exhaustion & Unverified Data)
    // -------------------------------------------------------------
    console.log("\n-> Running Test 4: Feedback State (4-round exhaustion & warnings)...");
    await page.click("#timelineTabBtn");
    await page.click("#scenarioBtn");
    await page.click('button:has-text("Hết 4 vòng tối ưu")');

    // Verify 4-round exhaustion banner
    const bannerText = await page.textContent(".exhausted-notice");
    if (!bannerText?.includes("Đã chạy tối đa 4 vòng tối ưu")) {
      throw new Error(`Expected 4-round exhaustion banner, got: '${bannerText}'`);
    }

    // Capture 04-empty-or-error-state.png
    const shot4 = path.join(SCREENSHOT_DIR, "04-empty-or-error-state.png");
    await page.screenshot({ path: shot4, fullPage: true });
    console.log(`✓ Captured: ${shot4} (Size: ${fs.statSync(shot4).size} bytes)`);
    results.push({ test: "04-empty-or-error-state", status: "PASS" });

    // Also verify null_prices scenario
    await page.click("#scenarioBtn");
    await page.click('button:has-text("Chi phí chưa xác minh (null)")');
    const warningText = await page.textContent(".incomplete-warning-badge");
    if (!warningText?.includes("Dự toán chưa đầy đủ")) {
      throw new Error(`Expected 'Dự toán chưa đầy đủ' warning, got: '${warningText}'`);
    }

    console.log("\n=== ALL PLAYWRIGHT E2E TESTS PASSED SUCCESSFULLY! ===");
    results.forEach((r) => console.log(`  [${r.status}] ${r.test}`));
  } catch (err) {
    console.error("E2E Test Failure:", err);
    process.exit(1);
  } finally {
    await browser.close();
    server.stop();
  }
}

main();
