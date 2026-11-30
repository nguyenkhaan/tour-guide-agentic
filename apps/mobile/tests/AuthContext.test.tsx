import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { Button, Text } from "react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { AuthApi, AuthTokens } from "../src/api/client/tourGuideApi";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";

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
  return (
    <>
      <Text>{auth.authStatus}</Text>
      <Text>{auth.identity?.email ?? "no-identity"}</Text>
      <Text>{auth.identity?.expires_at ?? "no-expiry"}</Text>
      <Text testID="temporary-selection">{temporary.needsRenewal ? "renew" : temporary.ids.join(",") || "none"}</Text>
      <Button title="login" onPress={() => void auth.login({ email: "traveler@example.com", password: "safe-password" })} />
      <Button title="refresh" onPress={() => void auth.refreshAccessToken()} />
      <Button title="logout" onPress={() => void auth.logout().catch(() => undefined)} />
      <Button title="remember" onPress={() => auth.rememberTripOnlyMemory({
        constraint_id: "temporary", trip_id: "trip-1", destination_id: "da-lat",
        expires_at: new Date(Date.now() + 60_000).toISOString(), storage: "session_only"
      })} />
    </>
  );
}

describe("AuthContext", () => {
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

  it("drops temporary IDs on token rotation and clears the selection on logout", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><Consumer /></AuthProvider>);
    fireEvent.press(screen.getByText("login"));
    await screen.findByText("authenticated");
    fireEvent.press(screen.getByText("remember"));
    expect(screen.getByTestId("temporary-selection")).toHaveTextContent("temporary");

    fireEvent.press(screen.getByText("refresh"));
    await waitFor(() => expect(screen.getByTestId("temporary-selection")).toHaveTextContent("renew"));
    fireEvent.press(screen.getByText("remember"));
    expect(screen.getByTestId("temporary-selection")).toHaveTextContent("temporary");

    fireEvent.press(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByTestId("temporary-selection")).toHaveTextContent("none"));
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
});
