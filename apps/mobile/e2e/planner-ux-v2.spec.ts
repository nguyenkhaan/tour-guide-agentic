import { expect, test, type Page, type Route } from "@playwright/test";
import path from "node:path";
import type { TripReviews } from "../src/api/client/tourGuideApi";

const SCREENSHOT_DIR =
  process.env.PIPELINE_SCREENSHOT_DIR ??
  path.resolve(
    __dirname,
    "../../../.pipeline/fe-planner-ux-v2/screenshots"
  );

const E2E_SYNTHETIC_ACCESS = ["mock", "e2e", "at"].join("-");
const E2E_SYNTHETIC_REFRESH = ["mock", "e2e", "rt"].join("-");

const SYNTHETIC_AUTH_TOKENS = {
  access_token: E2E_SYNTHETIC_ACCESS,
  refresh_token: E2E_SYNTHETIC_REFRESH,
  token_type: "bearer",
  expires_at: "2026-12-31T23:59:59Z",
  email: "traveler.e2e@example.com",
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
  },
  {
    destination_id: "nha-trang",
    name_vi: "Nha Trang",
    name_en: "Nha Trang",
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
  },
  {
    poi_id: "da-lat:poi:003",
    destination_id: "da-lat",
    name_vi: "Dinh III Bảo Đại",
    name_en: "Bao Dai Summer Palace",
    category: "culture",
    lat: 11.9301,
    lon: 108.4294,
    opening_hours: "Mo-Su 07:00-17:30",
    opening_hours_status: "verified",
    ticket_price_vnd: 30000,
    price_status: "verified",
    source_urls: ["https://example.org/dinh-iii"],
    ticket_prices: [],
    images: [],
    avg_visit_minutes: 60,
    tags: ["palace", "history"],
    source_url: "https://example.org/dinh-iii",
    license: "CC BY-SA 4.0",
    verified_at: "2026-11-14"
  },
  {
    poi_id: "da-lat:poi:016",
    destination_id: "da-lat",
    name_vi: "Ana Mandara Villas Dalat",
    name_en: "Ana Mandara Villas Dalat",
    category: "accommodation",
    lat: 11.9388,
    lon: 108.4263,
    opening_hours: "24/7",
    opening_hours_status: "verified",
    ticket_price_vnd: null,
    price_status: "unverified",
    source_urls: ["https://example.org/ana-mandara"],
    ticket_prices: [],
    images: [],
    avg_visit_minutes: 60,
    tags: ["hotel", "villa"],
    source_url: "https://example.org/ana-mandara",
    license: "CC BY-SA 4.0",
    verified_at: "2026-11-14"
  }
];

function createItineraryPayload(tripId: string, version: number, firstPoiId = "da-lat:poi:001") {
  const firstPoi = DA_LAT_POIS.find((p) => p.poi_id === firstPoiId) ?? DA_LAT_POIS[0];
  return {
    trip_id: tripId,
    run_id: `run-${tripId}`,
    destination_id: "da-lat",
    version,
    status: "planned",
    validation_status: "valid",
    planner_rounds: 1,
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
              slot_id: "slot-day1-1",
              poi_id: firstPoi.poi_id,
              poi_name: firstPoi.name_vi,
              destination_id: "da-lat",
              start_time: "08:30:00",
              end_time: "10:30:00",
              travel_minutes_from_prev: 0,
              walking_distance_m_from_prev: 0,
              travel_mode: "driving-car",
              travel_status: "verified",
              cost_vnd: firstPoi.ticket_price_vnd,
              cost_source: firstPoi.source_url,
              price_status: firstPoi.price_status,
              is_outdoor: true,
              opening_hours: firstPoi.opening_hours,
              opening_hours_status: "verified",
              note: "Điểm tham quan buổi sáng."
            },
            {
              slot_id: "slot-day1-2",
              poi_id: "da-lat:poi:003",
              poi_name: "Dinh III Bảo Đại",
              destination_id: "da-lat",
              start_time: "14:00:00",
              end_time: "15:30:00",
              travel_minutes_from_prev: null,
              walking_distance_m_from_prev: null,
              travel_mode: null,
              travel_status: "unverified",
              cost_vnd: 30000,
              cost_source: "https://example.org/dinh-iii",
              price_status: "verified",
              is_outdoor: false,
              opening_hours: "Mo-Su 07:00-17:30",
              opening_hours_status: "verified",
              note: "Tham quan biệt điện mùa hè."
            }
          ]
        },
        {
          day_number: 2,
          date: "2026-12-21",
          slots: [
            {
              slot_id: "slot-day2-1",
              poi_id: "da-lat:poi:002",
              poi_name: "Ga Đà Lạt",
              destination_id: "da-lat",
              start_time: "09:00:00",
              end_time: "10:30:00",
              travel_minutes_from_prev: 0,
              walking_distance_m_from_prev: 0,
              travel_mode: "driving-car",
              travel_status: "verified",
              cost_vnd: 50000,
              cost_source: "https://example.org/ga-da-lat",
              price_status: "verified",
              is_outdoor: false,
              opening_hours: "Mo-Su 07:30-17:00",
              opening_hours_status: "verified",
              note: "Chụp ảnh nhà ga cổ."
            }
          ]
        }
      ]
    },
    validation: {
      is_valid: true,
      status: "valid",
      violations: [],
      summary: {
        total_cost_vnd: 200000,
        has_incomplete_budget: false,
        total_activity_minutes: { "1": 210, "2": 90 },
        total_walking_distance_m: { "1": 0, "2": 0 },
        unverified_walking_legs: 1
      }
    }
  };
}

type MockApiState = {
  profile: Record<string, unknown>;
  trips: Array<Record<string, unknown>>;
  requireClarificationOnCreate: boolean;
  updateProfileCalls: number;
  deletedTripIds: string[];
  patchRequests: Array<Record<string, unknown>>;
  excludedMemoryIds: string[];
  replanRunStarted: boolean;
  runPollCount: number;
  replanPollCount: number;
};

function createInitialState(requireClarificationOnCreate = false): MockApiState {
  const confirmedItinerary = createItineraryPayload("trip-confirmed-1", 3);
  return {
    profile: {
      display_name: "Minh Anh",
      default_budget_vnd: 4_500_000,
      locale: "vi",
      preferences_json: {
        pace: "relaxed",
        interests: ["cafe", "food"],
        custom_interests: ["chụp ảnh film"],
        transport: "motorbike",
        travelers: { adults: 2, children: [] },
        notes: "Ưu tiên gần trung tâm"
      },
      created_at: "2026-11-12T00:00:00Z",
      updated_at: "2026-11-13T00:00:00Z"
    },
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
        weather_status: confirmedItinerary.weather_status,
        itinerary: confirmedItinerary.itinerary,
        validation: confirmedItinerary.validation,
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
    requireClarificationOnCreate,
    updateProfileCalls: 0,
    deletedTripIds: [],
    patchRequests: [],
    excludedMemoryIds: [],
    replanRunStarted: false,
    runPollCount: 0,
    replanPollCount: 0
  };
}

async function installMockApi(page: Page, state: MockApiState) {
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
      return json({ items: [] });
    }
    if (method === "GET" && pathname === "/api/profile") {
      return json(state.profile);
    }
    if (method === "PUT" && pathname === "/api/profile") {
      state.updateProfileCalls += 1;
      const body = req.postDataJSON() as Record<string, unknown>;
      state.profile = {
        ...state.profile,
        default_budget_vnd:
          body.default_budget_vnd !== undefined
            ? body.default_budget_vnd
            : state.profile.default_budget_vnd,
        preferences_json: body.preferences_json ?? state.profile.preferences_json
      };
      return json(state.profile);
    }
    if (method === "PATCH" && pathname === "/api/profile") {
      state.updateProfileCalls += 1;
      const body = req.postDataJSON() as Record<string, unknown>;
      state.profile = {
        ...state.profile,
        default_budget_vnd:
          body.default_budget_vnd !== undefined
            ? body.default_budget_vnd
            : state.profile.default_budget_vnd,
        preferences_json: body.preferences_json ?? state.profile.preferences_json
      };
      return json(state.profile);
    }
    if (method === "GET" && pathname === "/api/trips") {
      return json({ items: state.trips });
    }
    const tripMatch = pathname.match(/^\/api\/trips\/([^/]+)$/);
    if (tripMatch && method === "GET") {
      const trip = state.trips.find((t) => t.trip_id === tripMatch[1]) ?? state.trips[0];
      return json(trip);
    }
    if (tripMatch && method === "DELETE") {
      state.deletedTripIds.push(tripMatch[1]);
      state.trips = state.trips.filter((t) => t.trip_id !== tripMatch[1]);
      return route.fulfill({ status: 204, body: "" });
    }
    if (method === "POST" && pathname === "/api/trips") {
      const createdId = "trip-created-e2e";
      const baseItinerary = createItineraryPayload(createdId, 1);
      state.trips.unshift({
        trip_id: createdId,
        destination_id: "da-lat",
        requested_destination: "Đà Lạt",
        title: "Chuyến đi Đà Lạt mới",
        start_date: "2026-12-20",
        end_date: "2026-12-21",
        status: state.requireClarificationOnCreate ? "clarifying" : "ready_for_plan",
        itinerary_confirmation: "draft",
        version: 1,
        planner_rounds: 1,
        created_at: "2026-11-16T10:00:00Z",
        updated_at: "2026-11-16T10:00:00Z",
        expires_at: "2026-11-26T10:00:00Z",
        weather_status: baseItinerary.weather_status,
        itinerary: baseItinerary.itinerary,
        validation: baseItinerary.validation,
        completed_slot_ids: []
      });
      if (state.requireClarificationOnCreate) {
        return json({
          trip_id: createdId,
          run_id: "run-intake-ask",
          agent_session_id: null,
          destination_id: "da-lat",
          title: null,
          status: "clarifying",
          version: 1,
          profile: {
            destination_id: "da-lat",
            requested_destination: null,
            start_date: "2026-12-20",
            end_date: "2026-12-21",
            travelers: { adults: 2, children: [], mobility_notes: null },
            budget_vnd: { total: null, includes: [] },
            interests: ["cafe", "food"],
            pace: "relaxed",
            transport: "motorbike",
            language: "vi",
            hard_constraints: [],
            missing_info: ["budget"],
            route: "ask_user"
          },
          clarification_questions: [
            {
              question_id: "q-budget",
              field: "budget",
              prompt: "Ngân sách dự kiến cho chuyến đi là bao nhiêu?",
              answer_type: "integer",
              required: true,
              suggested_options: ["3.000.000 VNĐ", "5.000.000 VNĐ", "8.000.000 VNĐ"],
              allow_custom_input: true
            }
          ]
        });
      }
      return json({
        trip_id: createdId,
        run_id: "run-intake-plan",
        agent_session_id: null,
        destination_id: "da-lat",
        title: null,
        status: "ready_for_plan",
        version: 1,
        profile: {
          destination_id: "da-lat",
          requested_destination: null,
          start_date: "2026-12-20",
          end_date: "2026-12-21",
          travelers: { adults: 2, children: [], mobility_notes: null },
          budget_vnd: { total: 4_500_000, includes: [] },
          interests: ["cafe", "food"],
          pace: "relaxed",
          transport: "motorbike",
          language: "vi",
          hard_constraints: [],
          missing_info: [],
          route: "plan"
        },
        clarification_questions: []
      });
    }
    const patchProfileMatch = pathname.match(/^\/api\/trips\/([^/]+)\/profile$/);
    if (patchProfileMatch && method === "PATCH") {
      const trip = state.trips.find((item) => item.trip_id === patchProfileMatch[1]);
      if (trip) trip.version = 2;
      return json({
        trip_id: patchProfileMatch[1],
        run_id: "run-intake-ready",
        agent_session_id: null,
        destination_id: "da-lat",
        title: null,
        status: "ready_for_plan",
        version: 2,
        profile: {
          destination_id: "da-lat",
          requested_destination: null,
          start_date: "2026-12-20",
          end_date: "2026-12-21",
          travelers: { adults: 2, children: [], mobility_notes: null },
          budget_vnd: { total: 6_500_000, includes: [] },
          interests: ["cafe", "food"],
          pace: "relaxed",
          transport: "motorbike",
          language: "vi",
          hard_constraints: [],
          missing_info: [],
          route: "plan"
        },
        clarification_questions: []
      });
    }
    const planningMemoriesMatch = pathname.match(/^\/api\/trips\/([^/]+)\/planning-memories$/);
    if (planningMemoriesMatch && method === "GET") {
      const trip = state.trips.find((item) => item.trip_id === planningMemoriesMatch[1]);
      if (!trip) return json({ detail: "Trip not found" }, 404);
      return json({ trip_id: trip.trip_id, trip_version: trip.version, destination_id: trip.destination_id,
        trip_pace: "relaxed", candidates: [{ memory_id: "e2e-memory-food", kind: "food_preference", label: "Ăn chay", status: "eligible", scope: "global", sensitivity: "normal" }],
        applied: [], overridden: [], unavailable_applied_count: 0 });
    }
    const startRunMatch = pathname.match(/^\/api\/trips\/([^/]+)\/itinerary\/runs$/);
    if (startRunMatch && method === "POST") {
      state.runPollCount = 0;
      state.excludedMemoryIds = req.postDataJSON().excluded_memory_ids ?? [];
      return json(
        {
          run_id: "run-create-1",
          trip_id: startRunMatch[1],
          destination_id: "da-lat",
          status: "running",
          current_step: "gather_facts",
          round: 1,
          steps: [
            { step: "gather_facts", status: "running", round: 1, updated_at: "2026-11-16T10:00:00Z" },
            { step: "draft_itinerary", status: "pending", round: 1, updated_at: "2026-11-16T10:00:00Z" },
            { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-16T10:00:00Z" },
            { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-16T10:00:00Z" }
          ],
          result: null,
          error_detail: null,
          updated_at: "2026-11-16T10:00:00Z"
        },
        202
      );
    }
    const startReplanRunMatch = pathname.match(/^\/api\/trips\/([^/]+)\/itinerary\/replan\/runs$/);
    if (startReplanRunMatch && method === "POST") {
      state.replanRunStarted = true;
      state.replanPollCount = 0;
      return json(
        {
          run_id: "run-replan-1",
          trip_id: startReplanRunMatch[1],
          destination_id: "da-lat",
          status: "running",
          current_step: "gather_facts",
          round: 1,
          steps: [
            { step: "gather_facts", status: "running", round: 1, updated_at: "2026-11-16T10:05:00Z" },
            { step: "draft_itinerary", status: "pending", round: 1, updated_at: "2026-11-16T10:05:00Z" },
            { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-16T10:05:00Z" },
            { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-16T10:05:00Z" }
          ],
          result: null,
          error_detail: null,
          updated_at: "2026-11-16T10:05:00Z"
        },
        202
      );
    }
    const runStatusMatch = pathname.match(/^\/api\/trips\/([^/]+)\/itinerary\/runs\/([^/]+)$/);
    if (runStatusMatch && method === "GET") {
      const [, tripId, runId] = runStatusMatch;
      if (runId === "run-replan-1") {
        state.replanPollCount += 1;
        return json({
          run_id: runId,
          trip_id: tripId,
          destination_id: "da-lat",
          status: "completed",
          current_step: "validate_draft",
          round: 1,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-16T10:05:00Z" },
            { step: "draft_itinerary", status: "completed", round: 1, updated_at: "2026-11-16T10:05:01Z" },
            { step: "enrich_slots", status: "completed", round: 1, updated_at: "2026-11-16T10:05:02Z" },
            { step: "validate_draft", status: "completed", round: 1, updated_at: "2026-11-16T10:05:03Z" }
          ],
          result: createItineraryPayload(tripId, 4),
          error_detail: null,
          updated_at: "2026-11-16T10:05:03Z"
        });
      }
      state.runPollCount += 1;
      if (state.runPollCount === 1) {
        return json({
          run_id: runId,
          trip_id: tripId,
          destination_id: "da-lat",
          status: "running",
          current_step: "draft_itinerary",
          round: 1,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-16T10:00:00Z" },
            { step: "draft_itinerary", status: "running", round: 1, updated_at: "2026-11-16T10:00:01Z" },
            { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-16T10:00:01Z" },
            { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-16T10:00:01Z" }
          ],
          result: null,
          error_detail: null,
          updated_at: "2026-11-16T10:00:01Z"
        });
      }
      return json({
        run_id: runId,
        trip_id: tripId,
        destination_id: "da-lat",
        status: "completed",
        current_step: "validate_draft",
        round: 1,
        steps: [
          { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-16T10:00:00Z" },
          { step: "draft_itinerary", status: "completed", round: 1, updated_at: "2026-11-16T10:00:01Z" },
          { step: "enrich_slots", status: "completed", round: 1, updated_at: "2026-11-16T10:00:02Z" },
          { step: "validate_draft", status: "completed", round: 1, updated_at: "2026-11-16T10:00:03Z" }
        ],
        result: createItineraryPayload(tripId, 2),
        error_detail: null,
        updated_at: "2026-11-16T10:00:03Z"
      });
    }
    const patchItinMatch = pathname.match(/^\/api\/trips\/([^/]+)\/itinerary$/);
    if (patchItinMatch && method === "PATCH") {
      const body = req.postDataJSON() as Record<string, unknown>;
      state.patchRequests.push(body);
      const updated = createItineraryPayload(
        patchItinMatch[1],
        4,
        typeof body.poi_id === "string" ? body.poi_id : "da-lat:poi:002"
      );
      const trip = state.trips.find((t) => t.trip_id === patchItinMatch[1]);
      if (trip) {
        trip.version = 4;
        trip.itinerary = updated.itinerary;
      }
      return json({
        applied: true,
        candidate: updated.itinerary,
        validation: updated.validation,
        version: 4
      });
    }
    if (method === "GET" && /^\/api\/trips\/[^/]+\/companion$/.test(pathname)) {
      return json({ session: null, messages: { items: [], has_more: false, next_cursor: null }, active_run: null });
    }
    if (method === "GET" && pathname === "/api/agent-sessions") {
      return json({ items: [], next_cursor: null });
    }
    return json({ detail: `Unhandled mock route: ${method} ${pathname}` }, 404);
  });
}

async function assertDomGeometry(page: Page) {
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
}

async function loginThroughUi(page: Page) {
  await page.clock.setFixedTime(new Date("2026-11-16T12:00:00+07:00"));
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByTestId("email-input").fill("traveler.e2e@example.com");
  await page.getByTestId("password-input").fill("safe-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByTestId("bottom-tab-plan")).toBeVisible();
}

test.describe("fe-planner-ux-v2 Playwright E2E (Mobile & Tablet)", () => {
  test.beforeEach(async ({ page }) => {
    // Keep the calendar aligned with the fixed November scenario dates.
    await page.clock.setFixedTime(new Date("2026-11-16T08:00:00Z"));
  });

  test("opens the exact timeline slot for each review finding", async ({ page }) => {
    await installMockApi(page, createInitialState());
    const finding = {
      rule: "active_restriction", severity: "high", message: "Synthetic finding", suggestion: "Synthetic suggestion"
    } as const;
    const reviews: TripReviews = {
      trip_id: "trip-confirmed-1", destination_id: "da-lat", version: 3, review_round: 2,
      completion_status: "incomplete", has_high_findings: true, missing_reviewers: ["local_expert", "budget_checker"],
      reports: [{
        reviewer: "safety_reviewer", verdict: "request_changes",
        findings: [
          { ...finding, slot_ref: "slot-day1-1" },
          { ...finding, slot_ref: "slot-day1-2" },
          { ...finding, slot_ref: "slot-day2-1" },
          { ...finding, slot_ref: "removed-slot" }
        ]
      }]
    };
    await page.route("**/api/trips/trip-confirmed-1/reviews", (route) => route.fulfill({ status: 200, json: reviews }));
    await loginThroughUi(page);
    await page.getByTestId("bottom-tab-plan").click();
    await page.getByTestId("plan-card-trip-confirmed-1").click();
    const itinerary = page.getByTestId("itinerary-result-screen").last();
    const review = itinerary.getByTestId("trip-review-summary");
    await expect(review.getByRole("button")).toHaveCount(3);
    await expect(review.getByText("Hoạt động liên quan không còn trong lịch trình này.")).toBeVisible();

    for (const [findingLabel, slotId] of [
      [/Mức cao.*Ngày 1.*08:30/, "slot-day1-1"],
      [/Mức cao.*Ngày 1.*14:00/, "slot-day1-2"],
      [/Mức cao.*Ngày 2/, "slot-day2-1"]
    ] as const) {
      await review.getByRole("button", { name: findingLabel }).click();
      const selected = itinerary.getByTestId("selected-timeline-slot-row");
      await expect(selected.getByTestId(`slot-card-detail-press-${slotId}`)).toBeAttached();
      await expect(selected.getByTestId("timeline-slot-card")).toBeInViewport({ ratio: 0.5 });
      await expect(selected.getByText("Khu vực đang hạn chế")).toBeVisible();
    }
  });

  test("links blocking restriction warnings to the exact stop before review", async ({ page }) => {
    const state = createInitialState();
    const trip = state.trips[0];
    const restriction = {
      rule: "restricted_area_active", severity: "error", message: "Synthetic restriction"
    };
    Object.assign(trip, {
      status: "draft", itinerary_confirmation: "draft",
      validation: {
        ...createItineraryPayload("trip-confirmed-1", 3).validation, is_valid: false, status: "invalid",
        violations: [
          { ...restriction, slot_ref: "slot-day1-2" },
          { ...restriction, slot_ref: "slot-day2-1" }
        ]
      }
    });
    await installMockApi(page, state);
    const unreviewed: TripReviews = {
      trip_id: "trip-confirmed-1", destination_id: "da-lat", version: 3, review_round: 0,
      completion_status: "incomplete", has_high_findings: false,
      missing_reviewers: ["local_expert", "budget_checker", "safety_reviewer"], reports: []
    };
    await page.route("**/api/trips/trip-confirmed-1/reviews", (route) => route.fulfill({ status: 200, json: unreviewed }));
    await loginThroughUi(page);
    await page.getByTestId("bottom-tab-plan").click();
    await page.getByTestId("plan-card-trip-confirmed-1").click();

    const itinerary = page.getByTestId("itinerary-result-screen").last();
    const banner = itinerary.getByTestId("violation-banner");
    await expect(banner.getByRole("button", { name: /Khu vực đang hạn chế/ })).toHaveCount(2);
    await expect(itinerary.getByText("Cần đổi điểm dừng trước khi hội đồng kiểm tra lịch trình.")).toBeVisible();
    await banner.getByRole("button", { name: /Khu vực đang hạn chế.*Ngày 1.*14:00/ }).click();
    const selected = itinerary.getByTestId("selected-timeline-slot-row");
    await expect(selected.getByTestId("slot-card-detail-press-slot-day1-2")).toBeInViewport({ ratio: 0.5 });

    await itinerary.getByTestId("open-save-itinerary").click();
    const save = page.getByTestId("save-itinerary-screen");
    await expect(save.getByTestId("trip-review-summary")).toHaveCount(0);
    await expect(save.getByTestId("confirm-itinerary-button")).toBeDisabled();
    await save.getByRole("button", { name: /Khu vực đang hạn chế.*Ngày 2/ }).click();
    await expect(save).toBeHidden();
    await expect(selected.getByTestId("slot-card-detail-press-slot-day2-1")).toBeInViewport({ ratio: 0.5 });
    await expect(selected.getByText("Khu vực đang hạn chế")).toBeVisible();
  });

  test("keeps Hỏi AI clear of timeline cards and transit pills while scrolling", async ({
    page
  }, testInfo) => {
    const isTablet = testInfo.project.name === "tablet";
    await installMockApi(page, createInitialState(false));
    await loginThroughUi(page);
    await page.getByTestId("bottom-tab-plan").click();
    await page.getByTestId("plan-card-trip-confirmed-1").click();

    const itinerary = page.getByTestId("itinerary-result-screen").last();
    await expect(itinerary).toBeVisible();
    const assistant = itinerary.getByTestId("trip-assistant-entry");
    const cards = itinerary.getByTestId("timeline-slot-card");
    await expect(assistant).toHaveAccessibleName("Mở trợ lý chuyến đi");
    await expect(cards.first()).toBeAttached();
    await page.evaluate(() => document.fonts.ready);

    let visibleCards = 0;
    let visibleTransitPills = 0;
    let largestScrollOffset = 0;
    const timelineOffset = await cards.first().evaluate((card) => {
      let pane = card.parentElement;
      while (pane && !["auto", "scroll"].includes(getComputedStyle(pane).overflowY)) {
        pane = pane.parentElement;
      }
      if (!pane) throw new Error("Timeline scroll pane is missing");
      return Math.max(0, card.getBoundingClientRect().top - pane.getBoundingClientRect().top);
    });
    const offsets = [0, timelineOffset / 2, timelineOffset, timelineOffset + 160, 10000];
    for (const [index, offset] of offsets.entries()) {
      const actualOffset = await cards.first().evaluate((card, requestedOffset) => {
        let pane = card.parentElement;
        while (pane && !["auto", "scroll"].includes(getComputedStyle(pane).overflowY)) {
          pane = pane.parentElement;
        }
        if (!pane) throw new Error("Timeline scroll pane is missing");
        pane.scrollTop = requestedOffset;
        return pane.scrollTop;
      }, offset);
      largestScrollOffset = Math.max(largestScrollOffset, actualOffset);
      await expect(assistant).toBeVisible();
      const assistantBox = await assistant.boundingBox();
      if (!assistantBox) throw new Error("Assistant button has no bounds");
      expect(assistantBox.width).toBeGreaterThanOrEqual(44);
      expect(assistantBox.height).toBeGreaterThanOrEqual(44);

      const visibleRects = await cards.evaluateAll((elements) => elements.flatMap((card) => {
        let pane = card.parentElement;
        while (pane && !["auto", "scroll"].includes(getComputedStyle(pane).overflowY)) {
          pane = pane.parentElement;
        }
        if (!pane) throw new Error("Timeline scroll pane is missing");
        const paneRect = pane.getBoundingClientRect();
        const transit = card.parentElement?.parentElement?.previousElementSibling;
        const targets = [{ element: card, kind: "card" }];
        if (transit) targets.push({ element: transit, kind: "transit" });
        return targets.flatMap(({ element, kind }) => {
          const rect = element.getBoundingClientRect();
          const left = Math.max(rect.left, paneRect.left, 0);
          const top = Math.max(rect.top, paneRect.top, 0);
          const right = Math.min(rect.right, paneRect.right, innerWidth);
          const bottom = Math.min(rect.bottom, paneRect.bottom, innerHeight);
          return right > left && bottom > top ? [{ kind, left, top, right, bottom }] : [];
        });
      }));
      for (const rect of visibleRects) {
        const overlaps = assistantBox.x < rect.right &&
          assistantBox.x + assistantBox.width > rect.left &&
          assistantBox.y < rect.bottom &&
          assistantBox.y + assistantBox.height > rect.top;
        expect(overlaps, `Assistant overlaps ${rect.kind} at scroll offset ${actualOffset}`).toBe(false);
        if (rect.kind === "card") visibleCards += 1;
        else visibleTransitPills += 1;
      }
      await assertDomGeometry(page);
      if (index === 0 || index === 2) {
        const screenshot = index === 0
          ? isTablet ? "02-tablet-default-768x1024.png" : "01-mobile-default-390x844.png"
          : isTablet ? "03-tablet-scrolled-no-overlap-768x1024.png" : "04-mobile-scrolled-390x844.png";
        await page.screenshot({ path: path.join(SCREENSHOT_DIR, screenshot), fullPage: false });
      }
    }
    expect(largestScrollOffset).toBeGreaterThan(0);
    expect(visibleCards).toBeGreaterThan(0);
    expect(visibleTransitPills).toBeGreaterThan(0);
    await assistant.click();
    await expect(page.getByRole("heading", { name: "Trợ lý hành trình", exact: true })).toBeVisible();
    await expect(page.getByTestId("companion-composer")).toBeVisible();
  });

  test("verifies unified setup, tablet calendar, clarification chips, friendly generating, plans multi-select, map hygiene, stop edit & replan", async ({
    page
  }, testInfo) => {
    const isTablet = testInfo.project.name === "tablet";
    const state = createInitialState(true);
    await installMockApi(page, state);
    await loginThroughUi(page);

    // 1. Explore -> start planning -> select Da Lat -> routes directly to TripBasic (no create modal)
    await page.getByTestId("home-start-trip").click();
    await page.getByRole("radio", { name: /Đà Lạt/i }).click();
    await page.getByRole("button", { name: "Tiếp tục" }).click();
    await expect(page.getByTestId("plan-create-modal")).toHaveCount(0);

    // Verify DB auto-fill from GET /api/profile & dirty update-profile-defaults-btn
    const budgetInput = page.getByLabel("Ngân sách dự kiến");
    await expect(budgetInput).toHaveValue(/4\.?500\.?000|4500000/);
    await expect(page.getByTestId("update-profile-defaults-btn")).toHaveCount(0);
    await assertDomGeometry(page);

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "01-mobile-default-390x844.png"),
        fullPage: false
      });
    }

    // Open Calendar modal -> verify tablet bounded centered modal (maxWidth <= 420)
    await page.getByLabel("Mở lịch ngày khởi hành").click();
    const startCalendarCard = page
      .getByTestId("calendar-modal-card")
      .and(page.getByLabel("Chọn ngày khởi hành"));
    await expect(startCalendarCard).toBeVisible();
    const box = await startCalendarCard.boundingBox();
    expect(box).not.toBeNull();
    if (isTablet && box) {
      expect(box.width).toBeLessThanOrEqual(420);
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "03-interactive-state.png"),
        fullPage: false
      });
    }
    // Select start date (20/11/2026) and end date (22/11/2026) in CalendarView
    await startCalendarCard.getByLabel("20/11/2026").click();
    await page.getByLabel("Mở lịch ngày kết thúc").click();
    const endCalendarCard = page
      .getByTestId("calendar-modal-card")
      .and(page.getByLabel("Chọn ngày kết thúc"));
    await expect(endCalendarCard).toBeVisible();
    await endCalendarCard.getByLabel("22/11/2026").click();

    // Modify budget -> update-profile-defaults-btn becomes visible and saves PUT/PATCH /api/profile
    await budgetInput.fill("6000000");
    const saveDefaultsBtn = page.getByTestId("update-profile-defaults-btn");
    await expect(saveDefaultsBtn).toBeVisible();
    await saveDefaultsBtn.click();
    await expect.poll(() => state.updateProfileCalls).toBe(1);
    await expect(saveDefaultsBtn).toHaveCount(0);

    // 2. Submit TripBasic -> route === "ask_user" -> TripSuggestionsScreen
    await page.getByRole("button", { name: "Tiếp tục lập lịch trình" }).click();
    await expect(page.getByText("Ngân sách dự kiến cho chuyến đi là bao nhiêu?")).toBeVisible();
    await expect(page.getByText("3.000.000 VNĐ")).toBeVisible();
    await expect(page.getByTestId("clarification-custom-input-q-budget")).toHaveCount(0);

    await page.getByTestId("clarification-custom-option-q-budget").click();
    const customInput = page.getByTestId("clarification-custom-input-q-budget");
    await expect(customInput).toBeVisible();
    await customInput.fill("6.500.000 VNĐ");
    await assertDomGeometry(page);

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "04-feedback-state.png"),
        fullPage: false
      });
    }

    // Submit clarification -> summary -> explicitly start planning.
    await page.getByRole("button", { name: "Gửi câu trả lời" }).click();
    const foodMemory = page.getByRole("checkbox", { name: "Ăn chay" });
    await expect(foodMemory).toBeChecked();
    await foodMemory.click();
    await expect(foodMemory).not.toBeChecked();
    await page.getByRole("button", { name: "Tạo lịch trình với AI" }).click();
    await expect(page.getByTestId("generating-round-badge")).toBeVisible();
    expect(state.excludedMemoryIds).toEqual(["e2e-memory-food"]);
    const bodyTextGenerating = await page.locator("body").innerText();
    expect(bodyTextGenerating.toLowerCase()).not.toContain("validator");
    expect(bodyTextGenerating.toLowerCase()).not.toContain("planner");
    expect(bodyTextGenerating).not.toMatch(/gather_facts|draft_itinerary|enrich_slots|validate_draft/);

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "06-mobile-generating-390x844.png"),
        fullPage: false
      });
    }

    // Wait for PlanGenerating -> ItineraryResultScreen
    await expect(page.getByTestId("itinerary-result-screen")).toBeVisible({ timeout: 15_000 });
    await assertDomGeometry(page);

    // 3. The full-screen OSM map has no straight-line fallback or traffic layer.
    await page.getByTestId("open-trip-map").click();
    const map = page.getByTestId("trip-map-screen");
    await expect(map).toBeVisible();
    const mapFrame = map.frameLocator("iframe").first();
    await expect(mapFrame.locator("svg path, svg line")).toHaveCount(0);
    const layerPicker = map.getByTestId("map-layer-picker-btn");
    await layerPicker.click();
    await expect(layerPicker).toHaveAccessibleName("Lớp bản đồ: Vệ tinh");
    await layerPicker.click();
    await expect(layerPicker).toHaveAccessibleName("Lớp bản đồ: Tiêu chuẩn");

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "07-mobile-itinerary-map-390x844.png"),
        fullPage: false
      });
    }
    await map.getByTestId("trip-map-close").click();

    // 4. Stop Edit (AC 7): open the editor and its POI picker.
    await page.getByTestId("edit-plan-header-btn").click();
    await page.getByTestId("edit-stop-info-card").click();
    const catalogScreen = page.getByTestId("area-poi-catalog-screen");
    await expect(catalogScreen).toBeVisible();
    await expect(page.getByTestId("area-poi-sort-btn")).toBeVisible();
    await page.getByTestId("area-poi-sort-btn").click();
    const alphaSort = page.getByText("Tên A-Z").first();
    if (await alphaSort.isVisible()) {
      await alphaSort.click();
    }
    const pickPoi2 = page.getByTestId("select-poi-da-lat:poi:002").or(
      page.getByTestId("select-and-save-poi-da-lat:poi:002")
    );
    await pickPoi2.first().click();

    await expect(catalogScreen).toBeHidden();
    await expect(page.getByTestId("edit-stop-info-card")).toBeVisible();
    const startInput = page.getByTestId("edit-start-time-input");
    const endInput = page.getByTestId("edit-end-time-input");
    await startInput.fill("09:00");
    await endInput.fill("10:15");
    await page.getByTestId("edit-note-input").fill("Đi tàu cổ");
    await assertDomGeometry(page);

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "08-mobile-stop-edit-390x844.png"),
        fullPage: false
      });
    }

    await page.getByTestId("apply-itinerary-edit").click();
    await expect.poll(() => state.patchRequests.length).toBeGreaterThanOrEqual(1);
    expect(state.patchRequests[0]).toMatchObject({
      kind: "update_slot",
      poi_id: "da-lat:poi:002",
      start_time: "09:00",
      end_time: "10:15",
      note: "Đi tàu cổ"
    });

    // 5. AI Replan (AC 8)
    await expect(page.getByTestId("itinerary-result-screen")).toBeVisible();
    await page.getByRole("button", { name: "Tối ưu lại lịch" }).click();
    await expect(page.getByTestId("replan-itinerary-button")).toBeVisible();
    await page.getByText("Ưu tiên trong nhà").click();
    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "09-mobile-replan-390x844.png"),
        fullPage: false
      });
    }
    await page.getByTestId("replan-itinerary-button").click();
    await expect.poll(() => state.replanRunStarted).toBe(true);
    await expect(page.getByTestId("itinerary-result-screen").last()).toBeVisible({ timeout: 15_000 });

    // 6. PlansListScreen (AC 5): Navigate to Plan tab -> PlansList
    await page.getByTestId("bottom-tab-plan").last().click();
    const confirmedCard = page.getByTestId("plan-card-trip-confirmed-1");
    await expect(confirmedCard).toBeVisible();
    await expect(page.getByTestId("plan-card-trip-draft-2")).toBeVisible();
    await expect(page.getByText("Đã xác nhận")).toHaveCount(0);
    await expect(confirmedCard.getByText("Bản nháp", { exact: true })).toHaveCount(0);
    await expect(page.getByTestId("plan-card-trip-draft-2").getByText("Bản nháp", { exact: true })).toHaveCount(1);
    await expect(page.getByTestId("plan-card-trip-created-e2e").getByText("Bản nháp", { exact: true })).toHaveCount(1);
    await expect(page.getByTestId("plan-card-delete-trip-confirmed-1")).toHaveCount(0);
    await expect(page.getByTestId("plan-card-checkbox-trip-confirmed-1")).toHaveCount(0);
    await assertDomGeometry(page);

    if (isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "02-tablet-default-768x1024.png"),
        fullPage: false
      });
    }

    // Long-press card to enter multi-select mode (pointerdown + hold > 600ms)
    await confirmedCard.scrollIntoViewIfNeeded();
    const cardBox = await confirmedCard.boundingBox();
    expect(cardBox).not.toBeNull();
    if (cardBox) {
      await page.mouse.move(cardBox.x + cardBox.width / 2, cardBox.y + cardBox.height / 2);
      await page.mouse.down();
      await page.waitForTimeout(700);
      await page.mouse.up();
    }

    await expect(page.getByTestId("plan-card-checkbox-trip-confirmed-1")).toBeVisible();
    await expect(page.getByTestId("plans-select-all-btn")).toBeVisible();
    await expect(page.getByTestId("plans-bulk-delete-btn")).toBeVisible();

    if (!isTablet) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, "05-mobile-plans-multiselect-390x844.png"),
        fullPage: false
      });
    }

    await page.getByTestId("plans-select-all-btn").click();
    await page.getByTestId("plans-bulk-delete-btn").click();
    await expect(page.getByTestId("plans-list-delete-modal")).toBeVisible();
    await page.getByTestId("plans-list-delete-confirm-btn").click();
    await expect.poll(() => state.deletedTripIds.length).toBeGreaterThanOrEqual(2);
  });

  test("skips clarification and opens the summary when the profile is ready", async ({
    page
  }) => {
    const state = createInitialState(false);
    await installMockApi(page, state);
    await loginThroughUi(page);

    await page.getByTestId("home-start-trip").click();
    await page.getByRole("radio", { name: /Đà Lạt/i }).click();
    await page.getByRole("button", { name: "Tiếp tục" }).click();

    await page.getByLabel("Mở lịch ngày khởi hành").click();
    const startCard = page
      .getByTestId("calendar-modal-card")
      .and(page.getByLabel("Chọn ngày khởi hành"));
    await startCard.getByLabel("20/11/2026").click();
    await page.getByLabel("Mở lịch ngày kết thúc").click();
    const endCard = page
      .getByTestId("calendar-modal-card")
      .and(page.getByLabel("Chọn ngày kết thúc"));
    await endCard.getByLabel("22/11/2026").click();

    await page.getByRole("button", { name: "Tiếp tục lập lịch trình" }).click();
    await expect(page.getByRole("checkbox", { name: "Ăn chay" })).toBeChecked();
    await page.getByRole("button", { name: "Tạo lịch trình với AI" }).click();
    await expect(page.getByTestId("generating-round-badge")).toBeVisible();
    await expect(page.getByText("Làm rõ chuyến đi")).toHaveCount(0);
    await expect(page.getByTestId("itinerary-result-screen").last()).toBeVisible({ timeout: 15_000 });
    await assertDomGeometry(page);
  });
});
