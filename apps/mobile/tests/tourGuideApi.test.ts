import { createTourGuideApi } from "../src/api/client/tourGuideApi";

describe("TourGuideApi auth requests", () => {
  it("preserves intake and chat memory suggestions without issuing a memory write", async () => {
    const memorySuggestion = { status: "needs_clarification", proposals: [], message: "Chọn cách sử dụng" };
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () => new Response(
      JSON.stringify({ trip_id: "synthetic-trip", memory_suggestion: memorySuggestion }),
      { status: 201, headers: { "content-type": "application/json" } }
    ));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const intake = await api.createTripProfile({ destination_id: "da-lat", request_text: "Synthetic preference" });
    const chat = await api.sendTripAssistantMessage!("synthetic-trip", "synthetic-session", { content: "Synthetic preference", language: "vi" });
    expect(intake.memory_suggestion).toEqual(memorySuggestion);
    expect(chat.memory_suggestion).toEqual(memorySuggestion);
    expect(fetchSpy).toHaveBeenCalledTimes(2);
    expect(fetchSpy.mock.calls.every(([request]) => !(request as Request).url.includes("/api/memory"))).toBe(true);
  });
  it("forwards trip-only constraint IDs for synchronous and background planning", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () => new Response(JSON.stringify({ trip_id: "synthetic-trip" }), { status: 200, headers: { "content-type": "application/json" } }));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const ids = ["00000000-0000-4000-8000-000000000002"];
    await api.createItinerary("synthetic-trip", 2, undefined, ids);
    await api.startItineraryRun("synthetic-trip", 2, ids);
    for (const [request] of fetchSpy.mock.calls) {
      await expect((request as Request).json()).resolves.toEqual({ expected_version: 2, session_constraint_ids: ids });
    }
  });

  it("loads scoped planning memories and sends exclusions for both planner entry points", async () => {
    const payload = { trip_id: "synthetic-trip", trip_version: 5, candidates: [], applied: [], overridden: [] };
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () => new Response(JSON.stringify(payload), { status: 200, headers: { "content-type": "application/json" } }));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const excluded = ["00000000-0000-4000-8000-000000000003"];
    await expect(api.getTripPlanningMemories!("synthetic-trip")).resolves.toEqual(payload);
    await api.createItinerary("synthetic-trip", 5, undefined, undefined, excluded);
    await api.startItineraryRun("synthetic-trip", 5, undefined, excluded);
    const [read, sync, background] = fetchSpy.mock.calls.map(([request]) => request as Request);
    expect(new URL(read.url).pathname).toBe("/api/trips/synthetic-trip/planning-memories");
    for (const request of [sync, background]) {
      await expect(request.json()).resolves.toEqual({ expected_version: 5, excluded_memory_ids: excluded });
    }
  });
  it("only acknowledges high findings when the caller explicitly requests it", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () => new Response(
      JSON.stringify({ trip_id: "synthetic-trip" }),
      { status: 200, headers: { "content-type": "application/json" } }
    ));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    await api.confirmItinerary!("synthetic-trip", 4);
    await expect((fetchSpy.mock.calls[0][0] as Request).json()).resolves.toEqual({ expected_version: 4, acknowledge_high_findings: false });
    await api.confirmItinerary!("synthetic-trip", 4, true);
    await expect((fetchSpy.mock.calls[1][0] as Request).json()).resolves.toEqual({
      expected_version: 4, acknowledge_high_findings: true
    });
  });
  it("maps intake timeout without replaying the write", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation((input) => new Promise((_resolve, reject) => {
      (input as Request).signal.addEventListener("abort", () => reject(new DOMException("Synthetic timeout", "AbortError")));
    }));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", timeoutMs: 5 });
    await expect(api.createTrip({ request_text: "Synthetic request" })).rejects.toMatchObject({ kind: "unavailable" });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
  it("does not refresh or replay a successful trip write", async () => {
    const refreshAccessToken = jest.fn();
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(new Response(JSON.stringify({ trip_id: "synthetic-trip" }), { status: 201, headers: { "content-type": "application/json" } }));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "synthetic-access", refreshAccessToken });
    await api.createTrip({ request_text: "Synthetic trip request" });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(refreshAccessToken).not.toHaveBeenCalled();
    expect((fetchSpy.mock.calls[0][0] as Request).method).toBe("POST");
  });
  it("sends the login DTO as JSON without transforming the password", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "mock_at",
          refresh_token: "mock_rt",
          token_type: "bearer",
          expires_at: "2026-11-12T10:00:00Z",
          email: "nguyenkhaan@gmail.com",
          role: "user",
          status: "active"
        }),
        { headers: { "content-type": "application/json" }, status: 200 }
      )
    );

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    await api.login({ email: "nguyenkhaan@gmail.com", password: "cloudian" });

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [input, init] = fetchSpy.mock.calls[0];
    const request = input as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/auth/login");
    expect(request.method).toBe("POST");
    expect(request.headers.get("content-type")).toContain("application/json");
    await expect(request.json()).resolves.toEqual({ email: "nguyenkhaan@gmail.com", password: "cloudian" });
    expect(init).toBeUndefined();
  });

  it("refreshes once and retries a protected request with the new access token", async () => {
    let accessToken = "exp_at";
    const refreshAccessToken = jest.fn().mockImplementation(async () => {
      accessToken = "fr_at";
      return true;
    });
    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Authentication required" }), { headers: { "content-type": "application/json" }, status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ user_id: "traveler-1" }), { headers: { "content-type": "application/json" }, status: 200 }));

    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => accessToken,
      refreshAccessToken
    });

    await expect(api.getSession()).resolves.toEqual({ user_id: "traveler-1" });
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(fetchSpy).toHaveBeenCalledTimes(2);
    expect((fetchSpy.mock.calls[0][0] as Request).headers.get("authorization")).toBe("Bearer exp_at");
    expect((fetchSpy.mock.calls[1][0] as Request).headers.get("authorization")).toBe("Bearer fr_at");
  });

  it("does not retry when refresh fails", async () => {
    const refreshAccessToken = jest.fn().mockResolvedValue(false);
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Authentication required" }), { headers: { "content-type": "application/json" }, status: 401 })
    );
    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => "exp_at",
      refreshAccessToken
    });

    await expect(api.getSession()).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it.each([200, 401])("discards an old session response (%s) and never replays under the new account", async (status) => {
    let version = 1;
    let token = "at_a";
    let finish!: (response: Response) => void;
    const refreshAccessToken = jest.fn().mockResolvedValue(true);
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => token,
      getSessionVersion: () => version,
      sessionVersion: version,
      refreshAccessToken
    });
    const request = api.getSession();
    version = 2;
    token = "at_b";
    finish(new Response(JSON.stringify({ user_id: "account-a" }), { status, headers: { "content-type": "application/json" } }));
    await expect(request).rejects.toMatchObject({ kind: "cancelled" });
    await expect(api.getSession()).rejects.toMatchObject({ kind: "cancelled" });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(refreshAccessToken).not.toHaveBeenCalled();
  });
});

describe("TourGuideApi trip requests", () => {
  afterEach(() => {
    jest.useRealTimers();
    jest.restoreAllMocks();
  });

  function hangingFetch() {
    return jest.spyOn(global, "fetch").mockImplementation(
      (input) =>
        new Promise((_, reject) => {
          const signal = (input as Request).signal;
          signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        })
    );
  }

  it("createItinerary posts expected_version to the trip itinerary path", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ trip_id: "t-1", status: "planned" }), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(api.createItinerary("t-1", 3)).resolves.toEqual({ trip_id: "t-1", status: "planned" });

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/itinerary");
    expect(request.method).toBe("POST");
    await expect(request.json()).resolves.toEqual({ expected_version: 3 });
  });

  it("patchItinerary sends the discriminated edit body without replay", async () => {
    const payload = {
      applied: true,
      candidate: { destination_id: "da-lat", days: [] },
      validation: { is_valid: true, status: "valid", violations: [], summary: {
        total_cost_vnd: 0,
        has_incomplete_budget: false,
        total_activity_minutes: {},
        total_walking_distance_m: {},
        unverified_walking_legs: 0
      } },
      version: 4
    };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" }, status: 200 })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(api.patchItinerary?.("t-1", {
      kind: "note", expected_version: 3, slot_id: "d1-s1", note: "Mang nước"
    })).resolves.toEqual(payload);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/itinerary");
    expect(request.method).toBe("PATCH");
    await expect(request.json()).resolves.toEqual({
      kind: "note", expected_version: 3, slot_id: "d1-s1", note: "Mang nước"
    });
  });

  it("updateTripTitle sends PATCH /api/trips/{trip_id} and maps 409 to conflict", async () => {
    const updatedTrip = {
      trip_id: "t-1",
      destination_id: "da-lat",
      requested_destination: null,
      title: "Đà Lạt mùa hoa",
      start_date: null,
      end_date: null,
      status: "planned",
      version: 4,
      created_at: "2026-11-18T00:00:00Z",
      updated_at: "2026-11-18T00:01:00Z",
      expires_at: "2026-12-18T00:00:00Z"
    };
    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(updatedTrip), {
          headers: { "content-type": "application/json" },
          status: 200
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Trip state has changed" }), {
          headers: { "content-type": "application/json" },
          status: 409
        })
      );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(
      api.updateTripTitle?.("t-1", { expected_version: 3, title: "Đà Lạt mùa hoa" })
    ).resolves.toEqual(updatedTrip);

    const firstReq = fetchSpy.mock.calls[0][0] as Request;
    expect(firstReq.url).toBe("http://127.0.0.1:4000/api/trips/t-1");
    expect(firstReq.method).toBe("PATCH");
    await expect(firstReq.json()).resolves.toEqual({
      expected_version: 3,
      title: "Đà Lạt mùa hoa"
    });

    await expect(
      api.updateTripTitle?.("t-1", { expected_version: 3, title: "Đà Lạt mới" })
    ).rejects.toMatchObject({ kind: "conflict", status: 409 });
  });

  it("updateTripTitle maps 422 validation_error, 404 not_found, 503 unavailable, and 401 unauthorized", async () => {
    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "title must not be blank" }), {
          headers: { "content-type": "application/json" },
          status: 422
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Trip not found" }), {
          headers: { "content-type": "application/json" },
          status: 404
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Service temporarily unavailable" }), {
          headers: { "content-type": "application/json" },
          status: 503
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Authentication required" }), {
          headers: { "content-type": "application/json" },
          status: 401
        })
      );
    const refreshAccessToken = jest.fn().mockResolvedValue(false);
    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => "token",
      refreshAccessToken
    });

    await expect(
      api.updateTripTitle?.("t-1", { expected_version: 3, title: "   " })
    ).rejects.toMatchObject({ kind: "validation_error", status: 422 });
    await expect(
      api.updateTripTitle?.("t-missing", { expected_version: 3, title: "Hợp lệ" })
    ).rejects.toMatchObject({ kind: "unexpected", status: 404 });
    await expect(
      api.updateTripTitle?.("t-1", { expected_version: 3, title: "Hợp lệ" })
    ).rejects.toMatchObject({ kind: "unavailable", status: 503 });
    await expect(
      api.updateTripTitle?.("t-1", { expected_version: 3, title: "Hợp lệ" })
    ).rejects.toMatchObject({ kind: "unauthorized", status: 401 });

    expect(fetchSpy).toHaveBeenCalledTimes(4);
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
  });

  it("replanItinerary posts an explicit instruction and maps 409 to conflict", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Trip version conflict" }), {
        headers: { "content-type": "application/json" }, status: 409
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(api.replanItinerary?.("t-1", {
      expected_version: 3,
      preferences: ["indoor", "reduce_travel"],
      instruction: "Ưu tiên điểm trong nhà"
    })).rejects.toMatchObject({ kind: "conflict" });
    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/itinerary/replan");
    expect(request.method).toBe("POST");
    await expect(request.json()).resolves.toEqual({
      expected_version: 3,
      preferences: ["indoor", "reduce_travel"],
      instruction: "Ưu tiên điểm trong nhà"
    });
  });

  it("createTripSuggestions posts the version and uses the authenticated agent client", async () => {
    const payload = {
      trip_id: "t-1", run_id: "r-1", profile_version: 3, destination_id: "da-lat",
      status: "none", message: "No suitable places", items: []
    };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" }, status: 200 })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(api.createTripSuggestions("t-1", 3)).resolves.toEqual(payload);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/suggestions");
    expect(request.method).toBe("POST");
    expect(request.headers.get("authorization")).toBe("Bearer token");
    await expect(request.json()).resolves.toEqual({ expected_version: 3 });
  });

  it("createTripSuggestions maps an obsolete version to conflict", async () => {
    jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Trip version conflict" }), {
        headers: { "content-type": "application/json" }, status: 409
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    await expect(api.createTripSuggestions("t-1", 1)).rejects.toMatchObject({
      kind: "conflict", message: "Trip version conflict"
    });
  });

  it("agent calls use the long timeout while auth calls keep 10 seconds", async () => {
    jest.useFakeTimers();
    hangingFetch();
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    const login = api.login({ email: "a@b.vn", password: "x" });
    const itinerary = api.createItinerary("t-1", 1);
    const loginResult = expect(login).rejects.toMatchObject({ kind: "unavailable" });
    let itinerarySettled = false;
    itinerary.catch(() => undefined).finally(() => {
      itinerarySettled = true;
    });

    await jest.advanceTimersByTimeAsync(11_000);
    await loginResult;
    expect(itinerarySettled).toBe(false);

    await jest.advanceTimersByTimeAsync(600_000);
    await expect(itinerary).rejects.toMatchObject({ kind: "unavailable" });
  });

  it("allows route geometry requests to finish after the normal HTTP timeout", async () => {
    jest.useFakeTimers();
    jest.spyOn(global, "fetch").mockImplementation((input) => new Promise((resolve, reject) => {
      const request = input as Request;
      request.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      setTimeout(() => resolve(new Response(JSON.stringify({ destination_id: "da-lat", items: [] }), { status: 200, headers: { "content-type": "application/json" } })), 11_000);
    }));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const result = api.getDestinationRoutePaths("da-lat", [{ from_poi_id: "da-lat:poi:001", to_poi_id: "da-lat:poi:002", mode: "walking" }]);
    const completed = expect(result).resolves.toMatchObject({ items: [] });
    await jest.advanceTimersByTimeAsync(11_000);
    await completed;
  });

  it("maps 409 from createItinerary to conflict", async () => {
    jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Trip version conflict" }), {
        headers: { "content-type": "application/json" },
        status: 409
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(api.createItinerary("t-1", 1)).rejects.toMatchObject({
      kind: "conflict",
      message: "Trip version conflict"
    });
  });

  it("updateTripProfile patches the profile path with the answer", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ trip_id: "t-1" }), { headers: { "content-type": "application/json" }, status: 200 })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await api.updateTripProfile("t-1", { destination_id: "da-lat", expected_version: 2, request_text: "5 triệu" });

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/profile");
    expect(request.method).toBe("PATCH");
    await expect(request.json()).resolves.toEqual({ destination_id: "da-lat", expected_version: 2, request_text: "5 triệu" });
  });

  it("getTrip fetches trip details by trip_id", async () => {
    const mockTrip = { trip_id: "trip-123", destination_id: "da-lat", status: "planned", version: 2 };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(mockTrip), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    const result = await api.getTrip("trip-123");
    expect(result).toEqual(mockTrip);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/trip-123");
    expect(request.method).toBe("GET");
  });

  it("listTrips fetches all trips for the authenticated user", async () => {
    const mockList = { items: [{ trip_id: "trip-1", destination_id: "da-lat" }] };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(mockList), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    const result = await api.listTrips();
    expect(result).toEqual(mockList);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips");
    expect(request.method).toBe("GET");
  });

  it("listTrips passes destination_id and limit query parameters when provided", async () => {
    const mockList = { items: [] };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(mockList), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(api.listTrips({ destination_id: "nha-trang", limit: 10 })).resolves.toEqual(mockList);

    const request = fetchSpy.mock.calls[0][0] as Request;
    const parsedUrl = new URL(request.url);
    expect(`${parsedUrl.origin}${parsedUrl.pathname}`).toBe("http://127.0.0.1:4000/api/trips");
    expect(parsedUrl.searchParams.get("destination_id")).toBe("nha-trang");
    expect(parsedUrl.searchParams.get("limit")).toBe("10");
    expect(request.method).toBe("GET");
  });

  it("patchItinerary supports add_slot and remove_slot discriminated variants", async () => {
    const payload = {
      applied: true,
      candidate: { destination_id: "da-lat", days: [] },
      validation: {
        is_valid: true,
        status: "valid",
        violations: [],
        summary: {
          total_cost_vnd: 0,
          has_incomplete_budget: false,
          total_activity_minutes: {},
          total_walking_distance_m: {},
          unverified_walking_legs: 0
        }
      },
      version: 5
    };
    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" }, status: 200 })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" }, status: 200 })
      );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await api.patchItinerary?.("t-1", {
      kind: "add_slot",
      expected_version: 4,
      day_number: 1,
      poi_id: "da-lat:poi:002",
      start_time: "14:00",
      end_time: "15:30",
      note: "Chiều tham quan"
    });
    await api.patchItinerary?.("t-1", {
      kind: "remove_slot",
      expected_version: 5,
      slot_id: "d1-s2"
    });

    const addReq = fetchSpy.mock.calls[0][0] as Request;
    expect(addReq.method).toBe("PATCH");
    await expect(addReq.json()).resolves.toEqual({
      kind: "add_slot",
      expected_version: 4,
      day_number: 1,
      poi_id: "da-lat:poi:002",
      start_time: "14:00",
      end_time: "15:30",
      note: "Chiều tham quan"
    });

    const removeReq = fetchSpy.mock.calls[1][0] as Request;
    expect(removeReq.method).toBe("PATCH");
    await expect(removeReq.json()).resolves.toEqual({
      kind: "remove_slot",
      expected_version: 5,
      slot_id: "d1-s2"
    });
  });

  it("updateCompletedSlots posts to /api/trips/{trip_id}/completed-slots", async () => {
    const responseBody = {
      trip_id: "t-1",
      version: 6,
      completed_slot_ids: ["d1-s1"]
    };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(responseBody), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(
      api.updateCompletedSlots?.("t-1", {
        expected_version: 5,
        slot_id: "d1-s1",
        completed: true
      })
    ).resolves.toEqual(responseBody);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/completed-slots");
    expect(request.method).toBe("POST");
    await expect(request.json()).resolves.toEqual({
      expected_version: 5,
      slot_id: "d1-s1",
      completed: true
    });
  });

  it("patchItinerary supports replace_poi and reschedule discriminated variants", async () => {
    const payload = {
      applied: true,
      candidate: { destination_id: "da-lat", days: [] },
      validation: {
        is_valid: true,
        status: "valid",
        violations: [],
        summary: {
          total_cost_vnd: 0,
          has_incomplete_budget: false,
          total_activity_minutes: {},
          total_walking_distance_m: {},
          unverified_walking_legs: 0
        }
      },
      version: 7
    };
    const fetchSpy = jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" }, status: 200 })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(payload), { headers: { "content-type": "application/json" }, status: 200 })
      );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await api.patchItinerary?.("t-1", {
      kind: "replace_poi",
      expected_version: 6,
      slot_id: "d1-s1",
      poi_id: "da-lat:poi:005"
    });
    await api.patchItinerary?.("t-1", {
      kind: "reschedule",
      expected_version: 7,
      slot_id: "d1-s1",
      start_time: "09:00",
      end_time: "11:00"
    });

    const replaceReq = fetchSpy.mock.calls[0][0] as Request;
    expect(replaceReq.method).toBe("PATCH");
    await expect(replaceReq.json()).resolves.toEqual({
      kind: "replace_poi",
      expected_version: 6,
      slot_id: "d1-s1",
      poi_id: "da-lat:poi:005"
    });

    const rescheduleReq = fetchSpy.mock.calls[1][0] as Request;
    expect(rescheduleReq.method).toBe("PATCH");
    await expect(rescheduleReq.json()).resolves.toEqual({
      kind: "reschedule",
      expected_version: 7,
      slot_id: "d1-s1",
      start_time: "09:00",
      end_time: "11:00"
    });
  });

  it("replanItinerary forwards target_days and POI constraint arrays without user_id", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ trip_id: "t-1", status: "draft", version: 8 }), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await api.replanItinerary?.("t-1", {
      expected_version: 7,
      target_days: [2],
      must_include_poi_ids: ["da-lat:poi:005"],
      must_exclude_poi_ids: ["da-lat:poi:002"],
      preferences: ["indoor"]
    });

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/itinerary/replan");
    expect(request.method).toBe("POST");
    const sentBody = await request.json();
    expect(sentBody).toEqual({
      expected_version: 7,
      target_days: [2],
      must_include_poi_ids: ["da-lat:poi:005"],
      must_exclude_poi_ids: ["da-lat:poi:002"],
      preferences: ["indoor"]
    });
    expect(JSON.stringify(sentBody)).not.toContain("user_id");
  });

  it("confirmItinerary posts expected_version to /api/trips/{trip_id}/itinerary/confirm", async () => {
    const confirmedTrip = { trip_id: "t-1", version: 8, itinerary_confirmation: "confirmed" };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(confirmedTrip), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(api.confirmItinerary?.("t-1", 7)).resolves.toEqual(confirmedTrip);

    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/trips/t-1/itinerary/confirm");
    expect(request.method).toBe("POST");
    await expect(request.json()).resolves.toEqual({ expected_version: 7, acknowledge_high_findings: false });
  });

  it("updateCompletedSlots maps 409 conflict and 401 unauthorized cleanly", async () => {
    jest
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Trip version conflict" }), {
          headers: { "content-type": "application/json" },
          status: 409
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Authentication required" }), {
          headers: { "content-type": "application/json" },
          status: 401
        })
      );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await expect(
      api.updateCompletedSlots?.("t-1", { expected_version: 1, slot_id: "d1-s1", completed: true })
    ).rejects.toMatchObject({ kind: "conflict", status: 409 });

    await expect(
      api.updateCompletedSlots?.("t-1", { expected_version: 1, slot_id: "d1-s1", completed: true })
    ).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
  });
});

describe("TourGuideApi guide and trip assistant requests", () => {
  afterEach(() => jest.restoreAllMocks());

  it("lists and opens Guide entries through the generated paths", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () =>
      new Response(
        JSON.stringify({ destination_id: "da-lat", items: [] }),
        { status: 200, headers: { "content-type": "application/json" } }
      )
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });

    await api.listGuideEntries?.("da-lat", { language: "vi", query: "chợ", limit: 10 });
    const listRequest = fetchSpy.mock.calls[0][0] as Request;
    expect(new URL(listRequest.url).pathname).toBe("/api/destinations/da-lat/guide");
    expect(new URL(listRequest.url).searchParams.get("language")).toBe("vi");
    expect(new URL(listRequest.url).searchParams.get("query")).toBe("chợ");

    await api.getGuideEntry?.("da-lat", "da-lat:doc:market:vi", "vi");
    const detailRequest = fetchSpy.mock.calls[1][0] as Request;
    expect(new URL(detailRequest.url).pathname).toBe(
      "/api/destinations/da-lat/guide/da-lat%3Adoc%3Amarket%3Avi"
    );
    expect(new URL(detailRequest.url).searchParams.get("language")).toBe("vi");
  });

  it("creates and sends a trip assistant turn with persisted trip params", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () =>
      new Response(
        JSON.stringify({
          agent_session_id: "session-1",
          trip_id: "trip-1",
          destination_id: "da-lat",
          status: "active",
          created_at: "2026-11-18T00:00:00Z",
          updated_at: "2026-11-18T00:00:00Z"
        }),
        { status: 201, headers: { "content-type": "application/json" } }
      )
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await api.createTripAssistantSession?.("trip-1", { title: "Lịch trình" });
    const createRequest = fetchSpy.mock.calls[0][0] as Request;
    expect(createRequest.url).toBe("http://127.0.0.1:4000/api/trips/trip-1/assistant/sessions");
    expect(createRequest.method).toBe("POST");
    expect(createRequest.headers.get("authorization")).toBe("Bearer token");
    await expect(createRequest.json()).resolves.toEqual({ title: "Lịch trình" });

    await api.sendTripAssistantMessage?.("trip-1", "session-1", {
      content: "Mưa thì đi đâu?",
      language: "vi"
    });
    const messageRequest = fetchSpy.mock.calls[1][0] as Request;
    expect(messageRequest.url).toBe(
      "http://127.0.0.1:4000/api/trips/trip-1/assistant/sessions/session-1/messages"
    );
    expect(messageRequest.method).toBe("POST");
    await expect(messageRequest.json()).resolves.toEqual({ content: "Mưa thì đi đâu?", language: "vi" });
  });
});

describe("TourGuideApi token refresh", () => {
  afterEach(() => jest.restoreAllMocks());

  it("does not refresh or resend an authenticated request that succeeded", async () => {
    const refreshAccessToken = jest.fn().mockResolvedValue(true);
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ trip_id: "t-1", status: "clarifying" }), {
        headers: { "content-type": "application/json" },
        status: 201
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token", refreshAccessToken });

    await api.createTripProfile({ destination_id: "da-lat", request_text: "Đi Đà Lạt" });

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(refreshAccessToken).not.toHaveBeenCalled();
  });

  it("does not refresh on a non-401 error", async () => {
    const refreshAccessToken = jest.fn().mockResolvedValue(true);
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Trip version conflict" }), { headers: { "content-type": "application/json" }, status: 409 })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token", refreshAccessToken });

    await expect(api.createItinerary("t-1", 1)).rejects.toMatchObject({ kind: "conflict" });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(refreshAccessToken).not.toHaveBeenCalled();
  });
});


describe("TourGuideApi cancellation", () => {
  afterEach(() => jest.restoreAllMocks());

  it("aborts the in-flight itinerary request and reports cancelled", async () => {
    let fetchSignal: AbortSignal | undefined;
    jest.spyOn(global, "fetch").mockImplementation(
      (input) =>
        new Promise((_, reject) => {
          fetchSignal = (input as Request).signal;
          fetchSignal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const controller = new AbortController();

    const pending = api.createItinerary("t-1", 1, controller.signal);
    await Promise.resolve();
    controller.abort();

    await expect(pending).rejects.toMatchObject({ kind: "cancelled" });
    expect(fetchSignal?.aborted).toBe(true);
  });

  it("aborts an in-flight suggestions request", async () => {
    let fetchSignal: AbortSignal | undefined;
    jest.spyOn(global, "fetch").mockImplementation(
      (input) => new Promise((_, reject) => {
        fetchSignal = (input as Request).signal;
        fetchSignal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      })
    );
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const controller = new AbortController();
    const pending = api.createTripSuggestions("t-1", 1, controller.signal);
    await Promise.resolve();
    controller.abort();
    await expect(pending).rejects.toMatchObject({ kind: "cancelled" });
    expect(fetchSignal?.aborted).toBe(true);
  });
});

describe("TourGuideApi trip companion (D-27)", () => {
  afterEach(() => jest.restoreAllMocks());

  const ok = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { headers: { "content-type": "application/json" }, status });

  it("calls the five companion routes with the right method and path", async () => {
    const fetchSpy = jest.spyOn(global, "fetch").mockImplementation(async () => ok({ status: "running" }));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await api.getTripCompanion?.("t1");
    await api.listCompanionMessages?.("t1", { cursor: "c1", limit: 5 });
    await api.startCompanionRun?.("t1", { content: "Tiếp theo đi đâu?", language: "auto", client_turn_id: "ct-abcdefgh" });
    await api.getCompanionRun?.("t1", "r1");
    await api.cancelCompanionRun?.("t1", "r1");

    const requests = fetchSpy.mock.calls.map(([input]) => input as Request);
    expect(requests.map((r) => `${r.method} ${r.url}`)).toEqual([
      "GET http://127.0.0.1:4000/api/trips/t1/companion",
      "GET http://127.0.0.1:4000/api/trips/t1/companion/messages?cursor=c1&limit=5",
      "POST http://127.0.0.1:4000/api/trips/t1/companion/runs",
      "GET http://127.0.0.1:4000/api/trips/t1/companion/runs/r1",
      "POST http://127.0.0.1:4000/api/trips/t1/companion/runs/r1/cancel"
    ]);
    await expect(requests[2].json()).resolves.toEqual({
      content: "Tiếp theo đi đâu?",
      language: "auto",
      client_turn_id: "ct-abcdefgh"
    });
  });

  it("maps 409 from startCompanionRun to conflict", async () => {
    jest.spyOn(global, "fetch").mockResolvedValueOnce(ok({ detail: "running" }, 409));
    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000", getAccessToken: () => "token" });

    await expect(
      api.startCompanionRun?.("t1", { content: "x", language: "vi", client_turn_id: "ct-abcdefgh" })
    ).rejects.toMatchObject({ kind: "conflict", status: 409 });
  });
});
