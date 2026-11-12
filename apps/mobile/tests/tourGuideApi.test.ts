import { createTourGuideApi } from "../src/api/client/tourGuideApi";

describe("TourGuideApi auth requests", () => {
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
});
