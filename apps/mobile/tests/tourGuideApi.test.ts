import { createTourGuideApi } from "../src/api/client/tourGuideApi";

describe("TourGuideApi auth requests", () => {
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
          access_token: "access-token",
          refresh_token: "refresh-token",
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
    let accessToken = "expired-access-token";
    const refreshAccessToken = jest.fn().mockImplementation(async () => {
      accessToken = "fresh-access-token";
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
    expect((fetchSpy.mock.calls[0][0] as Request).headers.get("authorization")).toBe("Bearer expired-access-token");
    expect((fetchSpy.mock.calls[1][0] as Request).headers.get("authorization")).toBe("Bearer fresh-access-token");
  });

  it("does not retry when refresh fails", async () => {
    const refreshAccessToken = jest.fn().mockResolvedValue(false);
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Authentication required" }), { headers: { "content-type": "application/json" }, status: 401 })
    );
    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => "expired-access-token",
      refreshAccessToken
    });

    await expect(api.getSession()).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
});
