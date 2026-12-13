import { useState } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { Button, Text } from "react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { AuthApi, AuthTokens } from "../src/api/client/tourGuideApi";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";
import { TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import { useUiLanguage } from "../src/config/uiLanguage";

const tokens: AuthTokens = {
  access_token: "mock_at",
  refresh_token: "mock_rt",
  token_type: "bearer",
  expires_at: "2026-11-12T10:00:00Z",
  email: "traveler@example.com",
  display_name: "Traveler",
  role: "user",
  status: "active"
};

function createApi(): jest.Mocked<AuthApi> {
  return {
    getSession: jest.fn(),
    register: jest.fn().mockResolvedValue(tokens),
    login: jest.fn().mockResolvedValue(tokens),
    refresh: jest.fn().mockResolvedValue({
      access_token: "ref_at",
      token_type: "bearer",
      expires_at: "2026-11-12T11:00:00Z"
    }),
    logout: jest.fn().mockResolvedValue(undefined)
  };
}

function Consumer() {
  const auth = useAuth();
  const temporary = auth.readTripOnlyMemory("trip-1");
  const remember = (constraintId: string, ttlMs: number, tripId = "trip-1") => auth.rememberTripOnlyMemory({
    constraint_id: constraintId, trip_id: tripId, destination_id: "da-lat",
    expires_at: new Date(Date.now() + ttlMs).toISOString(), storage: "session_only"
  });
  return (
    <>
      <Text>{auth.authStatus}</Text>
      <Text>{auth.identity?.email ?? "no-identity"}</Text>
      <Text>{auth.identity?.expires_at ?? "no-expiry"}</Text>
      <Text testID="temporary-selection">{temporary.ids.join(",") || "none"}</Text>
      <Text testID="temporary-renewal">{temporary.needsRenewal ? "renew" : "ready"}</Text>
      <Text testID="other-renewal">{auth.readTripOnlyMemory("trip-2").needsRenewal ? "renew" : "ready"}</Text>
      <Button title="register" onPress={() => void auth.register({ email: "new@example.com", password: "safe-password" })} />
      <Button title="login" onPress={() => void auth.login({ email: "traveler@example.com", password: "safe-password" })} />
      <Button title="refresh" onPress={() => void auth.refreshAccessToken()} />
      <Button title="logout" onPress={() => void auth.logout().catch(() => undefined)} />
      <Button title="remember" onPress={() => remember("temporary", 60_000)} />
      <Button title="remember allergy" onPress={() => remember("allergy", 10_000)} />
      <Button title="remember pace" onPress={() => remember("pace", 60_000)} />
      <Button title="remember other trip" onPress={() => remember("other", 60_000, "trip-2")} />
      <Button title="continue without expired constraints" onPress={() => auth.acknowledgeTripOnlyRenewal("trip-1")} />
    </>
  );
}

describe("AuthContext", () => {
  it("loads the saved UI language after login and resets it on logout", async () => {
    const api = { ...createApi(), getProfile: jest.fn().mockResolvedValue({ locale: "en" }) };
    function Language() { const { language } = useUiLanguage(); return <Text testID="language">{language}</Text>; }
    render(<AuthProvider api={api}><Consumer /><Language /></AuthProvider>);
    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(screen.getByTestId("language")).toHaveTextContent("en"));
    fireEvent.press(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByTestId("language")).toHaveTextContent("vi"));
  });

  it("does not overwrite a newer language choice with a delayed profile response", async () => {
    let resolveProfile!: (profile: { locale: string }) => void;
    const api = { ...createApi(), getProfile: jest.fn().mockReturnValue(new Promise((resolve) => { resolveProfile = resolve; })) };
    function Language() { const { language, setLanguage } = useUiLanguage(); return <><Text testID="language">{language}</Text><Button title="choose English" onPress={() => setLanguage("en")} /></>; }
    render(<AuthProvider api={api}><Consumer /><Language /></AuthProvider>);
    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(api.getProfile).toHaveBeenCalled());
    fireEvent.press(screen.getByText("choose English"));
    await act(async () => { resolveProfile({ locale: "vi" }); });
    expect(screen.getByTestId("language")).toHaveTextContent("en");
  });
  it("keeps the session anonymous after register so the user logs in explicitly", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);

    fireEvent.press(screen.getByText("register"));

    await waitFor(() => expect(api.register).toHaveBeenCalledWith({ email: "new@example.com", password: "safe-password" }));
    expect(screen.getByText("anonymous")).toBeTruthy();
    expect(screen.getByText("no-identity")).toBeTruthy();
  });

  it("keeps tokens in memory and exposes only identity after login", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);

    expect(screen.getByText("anonymous")).toBeTruthy();
    fireEvent.press(screen.getByText("login"));

    await waitFor(() => expect(screen.getByText("authenticated")).toBeTruthy());
    expect(screen.getByText("traveler@example.com")).toBeTruthy();
    expect(api.login).toHaveBeenCalledWith({ email: "traveler@example.com", password: "safe-password" });
  });

  it("clears the in-memory session when refresh fails", async () => {
    const api = createApi();
    api.refresh.mockRejectedValue(new ApiClientError("unauthorized", "Expired", 401));
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);

    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(screen.getByText("authenticated")).toBeTruthy());
    fireEvent.press(screen.getByText("refresh"));

    await waitFor(() => expect(screen.getByText("anonymous")).toBeTruthy());
  });

  it("keeps the session authenticated and updates its expiry when refresh succeeds", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);

    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(screen.getByText("authenticated")).toBeTruthy());
    fireEvent.press(screen.getByText("refresh"));

    await waitFor(() => expect(api.refresh).toHaveBeenCalledWith("mock_rt"));
    expect(screen.getByText("2026-11-12T11:00:00Z")).toBeTruthy();
    expect(screen.getByText("authenticated")).toBeTruthy();
  });

  it("clears local tokens even if logout is unavailable", async () => {
    const api = createApi();
    api.logout.mockRejectedValue(new ApiClientError("unavailable", "Offline"));
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);

    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(screen.getByText("authenticated")).toBeTruthy());
    fireEvent.press(screen.getByText("logout"));

    await waitFor(() => expect(screen.getByText("anonymous")).toBeTruthy());
  });

  it("requires renewal after token rotation even when a new temporary constraint is added", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);
    fireEvent.press(screen.getByText("login"));
    await screen.findByText("authenticated");
    fireEvent.press(screen.getByText("remember"));
    expect(screen.getByTestId("temporary-selection")).toHaveTextContent("temporary");

    fireEvent.press(screen.getByText("refresh"));
    await waitFor(() => expect(screen.getByTestId("temporary-renewal")).toHaveTextContent("renew"));
    expect(screen.getByTestId("temporary-selection")).toHaveTextContent("none");
    fireEvent.press(screen.getByText("remember pace"));
    expect(screen.getByTestId("temporary-selection")).toHaveTextContent(/^pace$/);
    expect(screen.getByTestId("temporary-renewal")).toHaveTextContent("renew");

    fireEvent.press(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByTestId("temporary-selection")).toHaveTextContent("none"));
    expect(screen.getByTestId("temporary-renewal")).toHaveTextContent("ready");
  });

  it("keeps partial expiry pending for the affected trip until the user explicitly continues", async () => {
    const now = Date.now();
    const clock = jest.spyOn(Date, "now").mockReturnValue(now);
    try {
      render(<AuthProvider api={createApi()}><Consumer /></AuthProvider>);
      fireEvent.press(screen.getByText("login"));
      await screen.findByText("authenticated");
      fireEvent.press(screen.getByText("remember allergy"));
      fireEvent.press(screen.getByText("remember"));
      expect(screen.getByTestId("temporary-selection")).toHaveTextContent(/^allergy,temporary$/);

      clock.mockReturnValue(now + 10_000);
      fireEvent.press(screen.getByText("remember other trip"));
      expect(screen.getByTestId("temporary-selection")).toHaveTextContent(/^temporary$/);
      expect(screen.getByTestId("temporary-renewal")).toHaveTextContent("renew");

      fireEvent.press(screen.getByText("remember pace"));
      expect(screen.getByTestId("temporary-selection")).toHaveTextContent(/^temporary,pace$/);
      expect(screen.getByTestId("temporary-renewal")).toHaveTextContent("renew");
      expect(screen.getByTestId("other-renewal")).toHaveTextContent("ready");

      fireEvent.press(screen.getByText("continue without expired constraints"));
      expect(screen.getByTestId("temporary-selection")).toHaveTextContent(/^temporary,pace$/);
      expect(screen.getByTestId("temporary-renewal")).toHaveTextContent("ready");
    } finally {
      clock.mockRestore();
    }
  });

  it("ignores an old refresh and logout completion after a new login", async () => {
    const api = createApi();
    let completeRefresh!: (value: Awaited<ReturnType<AuthApi["refresh"]>>) => void;
    let completeLogout!: () => void;
    api.refresh.mockImplementation(() => new Promise((resolve) => { completeRefresh = resolve; }));
    api.logout.mockImplementation(() => new Promise((resolve) => { completeLogout = resolve; }));
    api.login.mockResolvedValueOnce(tokens).mockResolvedValueOnce({ ...tokens, email: "second@example.test", expires_at: "2026-11-12T12:00:00Z" });
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);
    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(screen.getByText(tokens.email)).toBeTruthy());
    fireEvent.press(screen.getByText("refresh"));
    fireEvent.press(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByText("anonymous")).toBeTruthy());
    fireEvent.press(screen.getByText("login"));
    await waitFor(() => expect(screen.getByText("second@example.test")).toBeTruthy());
    await act(async () => {
      completeRefresh({ access_token: "old_at", token_type: "bearer", expires_at: "2026-11-12T11:00:00Z" });
      completeLogout();
    });
    expect(screen.getByText("second@example.test")).toBeTruthy();
    expect(screen.getByText("2026-11-12T12:00:00Z")).toBeTruthy();
  });

  it("memoizes AuthContext and TripDraftContext values across unrelated parent re-renders", () => {
    const api = createApi();
    const authValues: Array<ReturnType<typeof useAuth>> = [];
    const draftValues: Array<ReturnType<typeof useTripDraft>> = [];

    function Probe() {
      authValues.push(useAuth());
      draftValues.push(useTripDraft());
      return null;
    }

    function Harness() {
      const [tick, setTick] = useState(0);
      return (
        <AuthProvider api={api}>
          <TripDraftProvider>
            <Button title={`tick-${tick}`} onPress={() => setTick((n) => n + 1)} />
            <Probe />
          </TripDraftProvider>
        </AuthProvider>
      );
    }

    render(<Harness />);
    fireEvent.press(screen.getByText("tick-0"));

    expect(authValues.length).toBeGreaterThanOrEqual(2);
    expect(authValues[0]).toBe(authValues[authValues.length - 1]);
    expect(draftValues[0]).toBe(draftValues[draftValues.length - 1]);
  });
});
