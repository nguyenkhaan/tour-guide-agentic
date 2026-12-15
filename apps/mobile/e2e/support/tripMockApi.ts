import { expect, type Locator, type Page, type Route } from "@playwright/test";

export const E2E_SYNTHETIC_ACCESS = ["mock", "e2e", "at"].join("-");
export const E2E_SYNTHETIC_REFRESH = ["mock", "e2e", "rt"].join("-");

export const SYNTHETIC_AUTH_TOKENS = {
  access_token: E2E_SYNTHETIC_ACCESS,
  refresh_token: E2E_SYNTHETIC_REFRESH,
  token_type: "bearer",
  expires_at: "2026-12-31T23:59:59Z",
  email: "traveler.e2e@example.com",
  display_name: "Minh Anh",
  role: "user",
  status: "active"
};

export const DESTINATIONS = [
  {
    destination_id: "da-lat",
    name_vi: "Đà Lạt",
    name_en: "Da Lat",
    timezone: "Asia/Ho_Chi_Minh",
    data_version: "2026.11.14"
  },
  {
    destination_id: "nha-trang",
    name_vi: "Nha Trang",
    name_en: "Nha Trang",
    timezone: "Asia/Ho_Chi_Minh",
    data_version: "2026.11.14"
  }
];

export const DA_LAT_POIS = [
  {
    poi_id: "da-lat:poi:001",
    destination_id: "da-lat",
    name_vi: "Thác Datanla",
    name_en: "Datanla Waterfall",
    category: "sightseeing",
    lat: 11.9028,
    lon: 108.4489,
    opening_hours: "Mo-Su 07:30-17:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 120000,
    price_status: "verified",
    source_urls: ["https://example.org/datanla"],
    ticket_prices: [],
    images: [],
    avg_visit_minutes: 90,
    tags: ["waterfall", "nature"],
    source_url: "https://example.org/datanla",
    license: "CC BY-SA 4.0",
    verified_at: "2026-11-14"
  },
  {
    poi_id: "da-lat:poi:002",
    destination_id: "da-lat",
    name_vi: "Ga Đà Lạt",
    name_en: "Da Lat Railway Station",
    category: "culture",
    lat: 11.9417,
    lon: 108.4549,
    opening_hours: "Mo-Su 07:30-17:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 50000,
    price_status: "verified",
    source_urls: ["https://example.org/ga-da-lat"],
    ticket_prices: [],
    images: [],
    avg_visit_minutes: 45,
    tags: ["heritage", "train"],
    source_url: "https://example.org/ga-da-lat",
    license: "CC BY-SA 4.0",
    verified_at: "2026-11-14"
  }
];

export type MockTripRecord = {
  trip_id: string;
  destination_id: string;
  requested_destination: string;
  title: string | null;
  start_date: string;
  end_date: string;
  status: string;
  itinerary_confirmation: "draft" | "confirmed";
  version: number;
  planner_rounds: number | null;
  created_at: string;
  updated_at: string;
  expires_at: string;
  profile: Record<string, unknown> | null;
  weather_status?: Record<string, string>;
  itinerary: Record<string, unknown> | null;
  validation: Record<string, unknown> | null;
  completed_slot_ids: string[];
};

export type MockState = {
  trips: MockTripRecord[];
  patchTitleCalls: Array<{ tripId: string; expected_version: unknown; title: unknown }>;
  routePathRequests: Array<Array<{ from_poi_id: string; to_poi_id: string; mode: string }>>;
};

export function createInitialState(): MockState {
  const itinerary = {
    destination_id: "da-lat",
    days: [
      {
        day_number: 1,
        date: "2026-12-20",
        slots: [
          {
            slot_id: "slot-day1-1",
            poi_id: "da-lat:poi:001",
            poi_name: "Thác Datanla",
            destination_id: "da-lat",
            start_time: "08:30:00",
            end_time: "10:30:00",
            travel_minutes_from_prev: 0,
            walking_distance_m_from_prev: 0,
            travel_mode: "driving-car",
            travel_status: "verified",
            cost_vnd: 120000,
            cost_source: "https://example.org/datanla",
            price_status: "verified",
            is_outdoor: true,
            opening_hours: "Mo-Su 07:30-17:00",
            opening_hours_status: "verified",
            note: "Điểm tham quan buổi sáng."
          },
          {
            slot_id: "slot-day1-2",
            poi_id: "da-lat:poi:002",
            poi_name: "Ga Đà Lạt",
            destination_id: "da-lat",
            start_time: "11:00:00",
            end_time: "12:00:00",
            travel_minutes_from_prev: 15,
            walking_distance_m_from_prev: 0,
            travel_mode: "driving-car",
            travel_status: "verified",
            cost_vnd: 50000,
            cost_source: "https://example.org/ga-da-lat",
            price_status: "verified",
            is_outdoor: false,
            opening_hours: "Mo-Su 07:30-17:00",
            opening_hours_status: "verified",
            note: "Ga cổ Đà Lạt."
          }
        ]
      }
    ]
  };
  const validation = {
    is_valid: true,
    status: "valid",
    violations: [],
    summary: {
      total_cost_vnd: 170000,
      has_incomplete_budget: false,
      total_activity_minutes: { "1": 180 },
      total_walking_distance_m: { "1": 0 },
      unverified_walking_legs: 0
    }
  };

  return {
    trips: [
      {
        trip_id: "trip-confirmed-1",
        destination_id: "da-lat",
        requested_destination: "Đà Lạt",
        title: "Nghỉ dưỡng Đà Lạt 2N1Đ",
        start_date: "2026-12-20",
        end_date: "2026-12-21",
        status: "planned",
        itinerary_confirmation: "confirmed",
        version: 3,
        planner_rounds: 1,
        created_at: "2026-11-15T08:00:00Z",
        updated_at: "2026-11-15T08:10:00Z",
        expires_at: "2026-11-25T08:00:00Z",
        profile: { budget_vnd: { total: 4_500_000 } },
        weather_status: { "2026-12-20": "available" },
        itinerary,
        validation,
        completed_slot_ids: []
      },
      {
        trip_id: "trip-draft-2",
        destination_id: "nha-trang",
        requested_destination: "Nha Trang",
        title: "Biển Nha Trang bản nháp",
        start_date: "2026-12-26",
        end_date: "2026-12-28",
        status: "draft",
        itinerary_confirmation: "draft",
        version: 1,
        planner_rounds: null,
        created_at: "2026-11-14T09:00:00Z",
        updated_at: "2026-11-14T09:05:00Z",
        expires_at: "2026-11-25T09:00:00Z",
        profile: null,
        itinerary: null,
        validation: null,
        completed_slot_ids: []
      }
    ],
    patchTitleCalls: [],
    routePathRequests: []
  };
}

export async function installMockApi(page: Page, state: MockState) {
  await page.route("**/api/**", async (route: Route) => {
    const req = route.request();
    const url = new URL(req.url());
    const pathname = url.pathname;
    const method = req.method();

    const json = (body: unknown, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(body)
      });

    if (method === "POST" && pathname === "/api/auth/login") {
      return json(SYNTHETIC_AUTH_TOKENS);
    }
    if (method === "GET" && pathname === "/api/destinations") {
      return json({ items: DESTINATIONS });
    }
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
          condition: "sunny",
          summary_vi: "Nắng nhẹ, mát mẻ",
          temp_min_c: 15,
          temp_max_c: 23,
          precip_prob_pct: 10
        }
      });
    }
    if (method === "POST" && pathname === "/api/destinations/da-lat/route-paths") {
      const body = req.postDataJSON() as {
        legs?: Array<{ from_poi_id: string; to_poi_id: string; mode: string }>;
      };
      const legs = body.legs ?? [];
      state.routePathRequests.push(legs);
      return json({
        destination_id: "da-lat",
        items: legs.map((leg) => ({
          from_poi_id: leg.from_poi_id,
          to_poi_id: leg.to_poi_id,
          mode: leg.mode,
          path_status: "verified",
          route_coordinates: [
            [11.9028, 108.4489],
            [11.922, 108.4519],
            [11.9417, 108.4549]
          ],
          distance_m: 1400,
          travel_minutes: 15,
          source: "openrouteservice",
          source_url: "https://api.heigit.org/openrouteservice/v2/directions/driving-car",
          calculated_at: "2026-11-18T00:00:00Z"
        }))
      });
    }
    if (method === "GET" && pathname === "/api/profile") {
      return json({
        display_name: "Minh Anh",
        default_budget_vnd: 4_500_000,
        locale: "vi",
        preferences_json: {
          pace: "relaxed",
          interests: ["cafe", "food"],
          transport: "motorbike",
          travelers: { adults: 2, children: [] }
        },
        created_at: "2026-11-12T00:00:00Z",
        updated_at: "2026-11-13T00:00:00Z"
      });
    }
    if (method === "GET" && pathname === "/api/trips") {
      return json({ items: state.trips });
    }
    const tripMatch = pathname.match(/^\/api\/trips\/([^/]+)$/);
    if (tripMatch && method === "GET") {
      const trip = state.trips.find((t) => t.trip_id === tripMatch[1]);
      if (!trip) return json({ detail: "Trip not found" }, 404);
      return json(trip);
    }
    if (tripMatch && method === "PATCH") {
      const trip = state.trips.find((t) => t.trip_id === tripMatch[1]);
      if (!trip) return json({ detail: "Trip not found" }, 404);
      const body = req.postDataJSON() as { expected_version?: unknown; title?: unknown };
      state.patchTitleCalls.push({
        tripId: tripMatch[1],
        expected_version: body.expected_version,
        title: body.title
      });
      if (typeof body.title !== "string" || !body.title.trim()) {
        return json({ detail: "title must not be blank" }, 422);
      }
      if (body.expected_version !== trip.version) {
        return json({ detail: "Trip state has changed; reload it and try again" }, 409);
      }
      trip.title = body.title.trim();
      trip.version += 1;
      trip.updated_at = "2026-11-18T01:00:00Z";
      return json(trip);
    }
    if (method === "GET" && pathname === "/api/agent-sessions") {
      return json({ items: [], next_cursor: null });
    }
    return json({ detail: `Unhandled mock route: ${method} ${pathname}` }, 404);
  });
}

export async function assertDomGeometry(page: Page) {
  const hasOverflow = await page.evaluate(() => {
    return document.documentElement.scrollWidth > document.documentElement.clientWidth;
  });
  expect(hasOverflow, "Screen has unintended horizontal scroll overflow").toBe(false);

  const brokenImages = await page.evaluate(() => {
    return Array.from(document.querySelectorAll("img"))
      .filter((img) => !img.complete || img.naturalWidth === 0)
      .map((img) => img.src);
  });
  expect(brokenImages, "Broken images detected").toEqual([]);

  const bodyText = await page.locator("body").innerText();
  expect(bodyText).not.toMatch(/\b(undefined|NaN|\[object Object\])\b/);
}

export async function assertTouchTarget44(locator: Locator, label: string) {
  const box = await locator.boundingBox();
  expect(box, `${label} boundingBox should exist`).not.toBeNull();
  if (box) {
    expect(box.width, `${label} width >= 44`).toBeGreaterThanOrEqual(44);
    expect(box.height, `${label} height >= 44`).toBeGreaterThanOrEqual(44);
  }
}

export async function loginThroughUi(page: Page) {
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Đã có tài khoản? Đăng nhập", exact: true }).click();
  await page.getByTestId("email-input").fill("traveler.e2e@example.com");
  await page.getByTestId("password-input").fill("safe-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByTestId("bottom-tab-plan").last()).toBeVisible();
}
