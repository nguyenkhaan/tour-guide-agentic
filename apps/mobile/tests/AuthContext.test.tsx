import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { Button, Text } from "react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { AuthApi, AuthTokens } from "../src/api/client/tourGuideApi";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";

const tokens: AuthTokens = {
  access_token: "access-token",
  refresh_token: "refresh-token",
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
      access_token: "refreshed-access-token",
      token_type: "bearer",
      expires_at: "2026-11-12T11:00:00Z"
    }),
    logout: jest.fn().mockResolvedValue(undefined)
  };
}

function Consumer() {
  const auth = useAuth();
  return (
    <>
      <Text>{auth.authStatus}</Text>
      <Text>{auth.identity?.email ?? "no-identity"}</Text>
      <Text>{auth.identity?.expires_at ?? "no-expiry"}</Text>
      <Button title="login" onPress={() => void auth.login({ email: "traveler@example.com", password: "safe-password" })} />
      <Button title="refresh" onPress={() => void auth.refreshAccessToken()} />
      <Button title="logout" onPress={() => void auth.logout().catch(() => undefined)} />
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

    await waitFor(() => expect(api.refresh).toHaveBeenCalledWith("refresh-token"));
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
});
