import { expect, test, type Page, type Route } from "@playwright/test";
import path from "node:path";

const SCREENSHOT_DIR =
  process.env.PIPELINE_SCREENSHOT_DIR ??
  path.resolve(__dirname, "../../../.pipeline/planner-lodging-refinement/screenshots");

const SYNTHETIC_AUTH_TOKENS = {
  access_token: ["mock", "e2e", "at"].join("-"),
  refresh_token: ["mock", "e2e", "rt"].join("-"),
  token_type: "bearer",
  expires_at: "2026-12-31T23:59:59Z",
  email: "traveler.lodging@example.com",
  display_name: "Minh Anh",
  role: "user",
  status: "active"
};

const DESTINATIONS = [
  {
    destination_id: "da-lat",
    name_vi: "Đà Lạt",
    name_en: "Da Lat",
    timezone: "Asia/Ho_Chi_Minh",
    data_version: "2026.11.14"
  }
];

const DA_LAT_POIS = [
  {
    poi_id: "da-lat:poi:001",
    destination_id: "da-lat",
    name_vi: "Thác Datanla",
    name_en: "Datanla Waterfall",
    category: "sightseeing",
    lat: 11.9028,
    lon: 108.4489,
    opening_hours: "Mo-Su 07:30-16:30",
    opening_hours_status: "verified",
    ticket_price_vnd: 80000,
    price_status: "verified",
    source_urls: [],
    ticket_prices: [],
    images: [],
    avg_visit_minutes: 90,
    tags: ["waterfall"],
    source_url: "https://example.org/datanla",
    license: "CC BY-SA 4.0",
    verified_at: "2026-11-14"
  },
  {
    poi_id: "da-lat:poi:026",
    destination_id: "da-lat",
    name_vi: "Ana Mandara Villas",
    name_en: "Ana Mandara Villas Dalat",
    category: "accommodation",
    lat: 11.9467,
    lon: 108.4239,
    opening_hours: null,
    opening_hours_status: "unverified",
    ticket_price_vnd: null,
    price_status: "unverified",
    source_urls: [],
    ticket_prices: [],
    images: [],
    avg_visit_minutes: null,
    tags: ["accommodation", "resort"],
    source_url: "https://example.org/ana-mandara",
    license: null,
    verified_at: "2026-11-14"
  }
];

function createLodgingTripPayload() {
  return {
    trip_id: "trip-lodging-1",
    destination_id: "da-lat",
    requested_destination: "Đà Lạt",
    title: "Đà Lạt 2N1Đ có lưu trú",
    start_date: "2026-12-20",
    end_date: "2026-12-21",
    status: "planned",
    itinerary_confirmation: "confirmed",
    version: 3,
    planner_rounds: 1,
    created_at: "2026-11-20T08:00:00Z",
    updated_at: "2026-11-20T08:10:00Z",
    expires_at: "2026-11-30T08:00:00Z",
    profile: {
      destination_id: "da-lat",
      start_date: "2026-12-20",
      end_date: "2026-12-21",
      travelers: { adults: 2, children: [] },
      budget_vnd: { total: 4_500_000, includes: ["stay", "food", "tickets"] },
      lodging: {
        mode: "selected",
        accommodation_poi_id: "da-lat:poi:026",
        drop_off_or_checkin_before_sightseeing: true
      },
      route: "plan",
      missing_info: []
    },
    weather_status: {
      "2026-12-20": "available",
      "2026-12-21": "available"
    },
    itinerary: {
      destination_id: "da-lat",
      days: [
        {
          day_number: 1,
          date: "2026-12-20",
          slots: [
            {
              slot_id: "slot-d1-dropoff",
              poi_id: "da-lat:poi:026",
              poi_name: "Ana Mandara Villas",
              destination_id: "da-lat",
              slot_role: "lodging_luggage_dropoff",
              start_time: "08:30:00",
              end_time: "09:00:00",
              travel_minutes_from_prev: 0,
              walking_distance_m_from_prev: 0,
              travel_mode: "driving-car",
              travel_status: "verified",
              cost_vnd: null,
              cost_source: null,
              price_status: "unverified",
              is_outdoor: false,
              opening_hours: null,
              opening_hours_status: "unverified",
              note: "Gửi hành lý trước giờ nhận phòng."
            },
            {
              slot_id: "slot-d1-sight",
              poi_id: "da-lat:poi:001",
              poi_name: "Thác Datanla",
              destination_id: "da-lat",
              slot_role: "activity",
              start_time: "09:30:00",
              end_time: "11:00:00",
              travel_minutes_from_prev: 15,
              walking_distance_m_from_prev: null,
              travel_mode: "driving-car",
              travel_status: "verified",
              cost_vnd: 160000,
              cost_source: "data/destinations/da-lat/pois.yaml",
              price_status: "verified",
              is_outdoor: true,
              opening_hours: "Mo-Su 07:30-16:30",
              opening_hours_status: "verified",
              note: "Tham quan thác."
            },
            {
              slot_id: "slot-d1-return",
              poi_id: "da-lat:poi:026",
              poi_name: "Ana Mandara Villas",
              destination_id: "da-lat",
              slot_role: "lodging_return",
              start_time: "19:00:00",
              end_time: "19:30:00",
              travel_minutes_from_prev: 15,
              walking_distance_m_from_prev: null,
              travel_mode: "driving-car",
              travel_status: "verified",
              cost_vnd: null,
              cost_source: null,
              price_status: "unverified",
              is_outdoor: false,
              opening_hours: null,
              opening_hours_status: "unverified",
              note: "Về chỗ nghỉ cuối ngày."
            }
          ]
        },
        {
          day_number: 2,
          date: "2026-12-21",
          slots: [
            {
              slot_id: "slot-d2-checkout",
              poi_id: "da-lat:poi:026",
              poi_name: "Ana Mandara Villas",
              destination_id: "da-lat",
              slot_role: "lodging_checkout",
              start_time: "08:30:00",
              end_time: "09:00:00",
              travel_minutes_from_prev: 0,
              walking_distance_m_from_prev: 0,
              travel_mode: "driving-car",
              travel_status: "verified",
              cost_vnd: null,
              cost_source: null,
              price_status: "unverified",
              is_outdoor: false,
              opening_hours: null,
              opening_hours_status: "unverified",
              note: "Trả phòng."
            }
          ]
        }
      ]
    },
    validation: {
      is_valid: true,
      status: "warning",
      violations: [
        {
          rule: "lodging_luggage_dropoff_unverified",
          severity: "warning",
          slot_ref: "slot-d1-dropoff",
          message: "Luggage drop-off policy is unverified.",
          suggestion: "Confirm with accommodation front desk."
        }
      ],
      summary: {
        total_cost_vnd: 160000,
        has_incomplete_budget: true,
        total_activity_minutes: { "1": 90, "2": 0 },
        total_walking_distance_m: { "1": 0, "2": 0 },
        unverified_walking_legs: 0
      }
    },
    completed_slot_ids: []
  };
}

async function assertDomGeometry(page: Page) {
  const hasOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth
  );
  expect(hasOverflow, "Screen has unintended horizontal scroll overflow").toBe(false);

  const brokenImages = await page.evaluate(() =>
    Array.from(document.querySelectorAll("img"))
      .filter((img) => !img.complete || img.naturalWidth === 0)
      .map((img) => img.src)
  );
  expect(brokenImages, "Broken images detected").toEqual([]);
}

test.describe("Lodging timeline & replan E2E (Mobile 390x844 & Tablet 768x1024)", () => {
  test("displays lodging role badges/warnings and submits structured lodging replan payload", async ({
    page
  }, testInfo) => {
    const isTablet = testInfo.project.name === "tablet";
    const capturedReplanPayloads: Array<Record<string, unknown>> = [];
    const trip = createLodgingTripPayload();

    const pageErrors: string[] = [];
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.route("**/api/**", async (route: Route) => {
      const req = route.request();
      const url = new URL(req.url());
      const pathname = url.pathname;
      const method = req.method();
      const json = (body: unknown, status = 200) =>
        route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

      if (method === "POST" && pathname === "/api/auth/login") return json(SYNTHETIC_AUTH_TOKENS);
      if (method === "GET" && pathname === "/api/destinations") return json({ items: DESTINATIONS });
      if (method === "GET" && pathname === "/api/destinations/da-lat/pois") {
        return json({
          destination_id: "da-lat",
          bounds: { north: 12.1, south: 11.65, east: 108.55, west: 108.2 },
          items: DA_LAT_POIS
        });
      }
      if (method === "GET" && pathname === "/api/destinations/da-lat/weather") {
        return json({
          destination_id: "da-lat",
          weather: {
            date: url.searchParams.get("target_date") ?? "2026-12-20",
            status: "available",
            temp_min_c: 15,
            temp_max_c: 23,
            precipitation_mm: 0,
            weather_code: 1,
            condition_vi: "Nắng nhẹ, mát mẻ",
            condition_en: "Mostly clear",
            source: "open-meteo",
            fetched_at: "2026-11-20T08:00:00Z"
          }
        });
      }
      if (method === "POST" && pathname === "/api/destinations/da-lat/route-paths") return json({ items: [] });
      if (method === "GET" && pathname === "/api/profile") {
        return json({ display_name: "Minh Anh", default_budget_vnd: 4_500_000, locale: "vi", preferences_json: {} });
      }
      if (method === "GET" && pathname === "/api/agent-sessions") {
        return json({ items: [], next_cursor: null });
      }
      if (method === "GET" && pathname === "/api/trips") return json({ items: [trip] });
      if (method === "GET" && pathname === `/api/trips/${trip.trip_id}`) return json(trip);
      if (method === "GET" && pathname === `/api/trips/${trip.trip_id}/reviews`) {
        return json({
          trip_id: trip.trip_id,
          destination_id: "da-lat",
          version: trip.version,
          review_round: 1,
          completion_status: "complete",
          has_high_findings: false,
          missing_reviewers: [],
          reports: []
        });
      }
      if (method === "GET" && pathname === `/api/trips/${trip.trip_id}/alerts`) {
        return json({ items: [] });
      }
      if (
        (method === "POST" && pathname === `/api/trips/${trip.trip_id}/itinerary/replan/runs`) ||
        (method === "GET" && pathname === `/api/trips/${trip.trip_id}/itinerary/runs/replan-run-1`)
      ) {
        if (method === "POST") {
          capturedReplanPayloads.push(req.postDataJSON() as Record<string, unknown>);
        }
        return json(
          {
            run_id: "replan-run-1",
            trip_id: trip.trip_id,
            destination_id: "da-lat",
            status: "completed",
            current_step: "validate_draft",
            round: 1,
            steps: [],
            result: {
              trip_id: trip.trip_id,
              run_id: "replan-run-1",
              destination_id: "da-lat",
              version: 4,
              status: "draft",
              validation_status: "warning",
              planner_rounds: 1,
              weather_status: trip.weather_status,
              itinerary: trip.itinerary,
              validation: trip.validation,
              review_round: 1,
              review_complete: true,
              requires_user_attention: false,
              has_high_findings: false
            },
            updated_at: "2026-11-20T08:11:00Z"
          },
          method === "POST" ? 202 : 200
        );
      }
      return json({ detail: `Unhandled mock route: ${method} ${pathname}` }, 404);
    });

    await page.goto("/", { waitUntil: "networkidle" });
    await page.getByTestId("email-input").fill("traveler.lodging@example.com");
    await page.getByTestId("password-input").fill("SyntheticPass123!");
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();

    await page.getByTestId("bottom-tab-plan").last().click();
    await page.getByTestId(`plan-card-${trip.trip_id}`).click();
    await expect(page.getByTestId("itinerary-result-screen")).toBeVisible();
    await expect(page.getByTestId("slot-role-badge-slot-d1-dropoff")).toBeVisible();
    await expect(page.getByTestId("slot-role-badge-slot-d1-return")).toBeVisible();
    await page.getByTestId("slot-role-badge-slot-d1-dropoff").scrollIntoViewIfNeeded();
    await assertDomGeometry(page);

    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: path.join(
        SCREENSHOT_DIR,
        isTablet ? "02-tablet-timeline-768x1024.png" : "01-mobile-timeline-390x844.png"
      ),
      fullPage: false
    });

    await page.getByRole("button", { name: "Tối ưu lại lịch" }).click();
    await expect(page.getByTestId("replan-lodging-mode-selected")).toBeVisible();
    await page.getByTestId("replan-lodging-mode-selected").click();
    await page.getByTestId("replan-select-accommodation-btn").click();
    await expect(page.getByTestId("area-poi-catalog-screen")).toBeVisible();
    await page.getByTestId("select-and-save-poi-da-lat:poi:026").click();
    await expect(page.getByTestId("area-poi-catalog-screen")).toBeHidden();
    await expect(page.getByTestId("replan-lodging-arrival-first-chip")).toBeVisible();
    await page.getByTestId("replan-lodging-mode-selected").scrollIntoViewIfNeeded();
    await assertDomGeometry(page);

    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: path.join(
        SCREENSHOT_DIR,
        isTablet ? "04-tablet-replan-768x1024.png" : "03-mobile-replan-390x844.png"
      ),
      fullPage: false
    });

    await page.getByTestId("replan-itinerary-button").click();
    await expect.poll(() => capturedReplanPayloads.length).toBeGreaterThanOrEqual(1);
    expect(capturedReplanPayloads[0]).toMatchObject({
      expected_version: 3,
      lodging_mode: "selected",
      accommodation_poi_id: "da-lat:poi:026"
    });
    expect(pageErrors, "Unexpected uncaught page errors").toEqual([]);
  });
});
