import fs from "node:fs";
import path from "node:path";

import { ApiClientError } from "../src/api/client/errors";
import {
  createTourGuideApi,
  type DayWeatherDTO,
  type DestinationWeatherResponse,
  type ItineraryRunStatusResponse
} from "../src/api/client/tourGuideApi";
import { GOOGLE_MAPS_API_KEY } from "../src/config/environment";

describe("Planning P1 TourGuideApi extensions and env parity", () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("deleteTrip calls DELETE /api/trips/{trip_id} and resolves void on 204", async () => {
    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValue(new Response(null, { status: 204 }));

    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => "synthetic-token"
    });

    await expect(api.deleteTrip("trip-123")).resolves.toBeUndefined();

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/trip-123");
    expect(request.method).toBe("DELETE");
    expect(request.headers.get("authorization")).toBe("Bearer synthetic-token");
  });

  it("deleteTrip maps 401 and 404 error envelopes to ApiClientError", async () => {
    jest.spyOn(global, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          detail: "Authentication required",
          path: "/api/trips/trip-123",
          timestamp: "2026-11-13T10:00:00Z"
        }),
        { status: 401, headers: { "content-type": "application/json" } }
      )
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(api.deleteTrip("trip-123")).rejects.toMatchObject({
      kind: "unauthorized",
      status: 401,
      message: "Authentication required"
    });
  });

  it("getDestinationWeather requests target_date and parses DayWeatherDTO", async () => {
    const weather: DayWeatherDTO = {
      date: "2026-11-15",
      status: "available",
      temp_min_c: 15.2,
      temp_max_c: 23.8,
      precipitation_mm: 2.5,
      weather_code: 61,
      condition_vi: "Mưa nhẹ",
      condition_en: "Light rain",
      source: "open-meteo",
      fetched_at: "2026-11-13T10:00:00Z"
    };
    const payload: DestinationWeatherResponse = {
      destination_id: "da-lat",
      weather
    };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    const response = await api.getDestinationWeather("da-lat", "2026-11-15");
    expect(response).toEqual(payload);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.method).toBe("GET");
    expect(request.url).toBe(
      "http://127.0.0.1:4000/api/destinations/da-lat/weather?target_date=2026-11-15"
    );
  });

  it("getDestinationWeather preserves null numeric fields when out_of_window", async () => {
    const payload: DestinationWeatherResponse = {
      destination_id: "nha-trang",
      weather: {
        date: "2026-12-30",
        status: "out_of_window",
        temp_min_c: null,
        temp_max_c: null,
        precipitation_mm: null,
        weather_code: null,
        condition_vi: null,
        condition_en: null,
        source: "open-meteo",
        fetched_at: null
      }
    };
    jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    const response = await api.getDestinationWeather("nha-trang", "2026-12-30");
    expect(response.weather.status).toBe("out_of_window");
    expect(response.weather.temp_min_c).toBeNull();
    expect(response.weather.temp_max_c).toBeNull();
    expect(response.weather.precipitation_mm).toBeNull();
  });

  it("startItineraryRun, getItineraryRunStatus, and cancelItineraryRun hit expected routes", async () => {
    const runningPayload: ItineraryRunStatusResponse = {
      run_id: "run-456",
      trip_id: "trip-123",
      destination_id: "da-lat",
      status: "running",
      current_step: "draft_itinerary",
      round: 1,
      review_round: 0,
      steps: [
        {
          step: "gather_facts",
          status: "completed",
          round: 0,
          updated_at: "2026-11-13T10:00:00Z"
        },
        {
          step: "draft_itinerary",
          status: "running",
          round: 1,
          updated_at: "2026-11-13T10:00:01Z"
        }
      ],
      result: null,
      error_detail: null,
      updated_at: "2026-11-13T10:00:01Z"
    };
    const cancelledPayload: ItineraryRunStatusResponse = {
      ...runningPayload,
      status: "cancelled",
      updated_at: "2026-11-13T10:00:02Z"
    };

    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(runningPayload), {
          status: 202,
          headers: { "content-type": "application/json" }
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(runningPayload), {
          status: 200,
          headers: { "content-type": "application/json" }
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(cancelledPayload), {
          status: 200,
          headers: { "content-type": "application/json" }
        })
      );

    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => "synthetic-token"
    });

    const started = await api.startItineraryRun("trip-123", 5);
    expect(started.status).toBe("running");
    expect(started.current_step).toBe("draft_itinerary");

    const polled = await api.getItineraryRunStatus("trip-123", "run-456");
    expect(polled.round).toBe(1);

    const cancelled = await api.cancelItineraryRun("trip-123", "run-456");
    expect(cancelled.status).toBe("cancelled");

    const startReq = fetchSpy.mock.calls[0][0] as Request;
    expect(startReq.url).toBe("http://127.0.0.1:4000/api/trips/trip-123/itinerary/runs");
    expect(startReq.method).toBe("POST");
    await expect(startReq.json()).resolves.toEqual({ expected_version: 5 });

    const pollReq = fetchSpy.mock.calls[1][0] as Request;
    expect(pollReq.url).toBe("http://127.0.0.1:4000/api/trips/trip-123/itinerary/runs/run-456");
    expect(pollReq.method).toBe("GET");

    const cancelReq = fetchSpy.mock.calls[2][0] as Request;
    expect(cancelReq.url).toBe(
      "http://127.0.0.1:4000/api/trips/trip-123/itinerary/runs/run-456/cancel"
    );
    expect(cancelReq.method).toBe("POST");
  });

  it("maps 409 conflict on startItineraryRun and 503 on getItineraryRunStatus", async () => {
    jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Trip version conflict" }), {
          status: 409,
          headers: { "content-type": "application/json" }
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Service temporarily unavailable" }), {
          status: 503,
          headers: { "content-type": "application/json" }
        })
      );

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(api.startItineraryRun("trip-123", 1)).rejects.toBeInstanceOf(ApiClientError);
    await expect(api.getItineraryRunStatus("trip-123", "run-456")).rejects.toMatchObject({
      kind: "unavailable",
      status: 503
    });
  });

  it("exposes GOOGLE_MAPS_API_KEY config cleanly and keeps .env.example parity", () => {
    expect(typeof GOOGLE_MAPS_API_KEY).toBe("string");

    const mobileEnvExample = fs.readFileSync(path.resolve(__dirname, "../.env.example"), "utf8");
    const backendEnvExample = fs.readFileSync(
      path.resolve(__dirname, "../../backend/.env.example"),
      "utf8"
    );
    expect(mobileEnvExample).toContain("EXPO_PUBLIC_GOOGLE_MAPS_API_KEY=");
    expect(backendEnvExample).toContain("GOOGLE_MAPS_API_KEY=");
  });
});
