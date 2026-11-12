import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { AuthApi, AuthTokens } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AuthScreen } from "../src/features/auth/AuthScreen";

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
    refresh: jest.fn(),
    logout: jest.fn()
  };
}

describe("AuthScreen", () => {
  it("validates login fields before calling the API", () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthScreen mode="login" onSwitchMode={jest.fn()} /></AuthProvider>);

    fireEvent.press(screen.getByText("Đăng nhập"));

    expect(screen.getByText("Nhập email hợp lệ.")).toBeTruthy();
    expect(screen.getByText("Mật khẩu cần ít nhất 8 ký tự.")).toBeTruthy();
    expect(api.login).not.toHaveBeenCalled();
  });

  it("submits normalized login input", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthScreen mode="login" onSwitchMode={jest.fn()} /></AuthProvider>);

    fireEvent.changeText(screen.getByTestId("email-input"), " TRAVELER@EXAMPLE.COM ");
    fireEvent.changeText(screen.getByTestId("password-input"), "safe-password");
    fireEvent.press(screen.getByText("Đăng nhập"));

    await waitFor(() => expect(api.login).toHaveBeenCalledWith({ email: "traveler@example.com", password: "safe-password" }));
  });

  it("shows a safe conflict message from register", async () => {
    const api = createApi();
    api.register.mockRejectedValue(new ApiClientError("conflict", "Already registered", 409));
    render(<AuthProvider api={api}><AuthScreen mode="register" onSwitchMode={jest.fn()} /></AuthProvider>);

    fireEvent.changeText(screen.getByTestId("email-input"), "traveler@example.com");
    fireEvent.changeText(screen.getByTestId("password-input"), "safe-password");
    fireEvent.changeText(screen.getByTestId("confirm-password-input"), "safe-password");
    fireEvent.press(screen.getByTestId("terms-checkbox"));
    fireEvent.press(screen.getByRole("button", { name: "Đăng ký" }));

    await waitFor(() => expect(screen.getByText("Email này đã được đăng ký. Hãy đăng nhập thay vì tạo tài khoản mới.")).toBeTruthy());
  });

  it("lets the user reveal and hide a password", () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthScreen mode="login" onSwitchMode={jest.fn()} /></AuthProvider>);

    const password = screen.getByTestId("password-input");
    expect(password.props.secureTextEntry).toBe(true);
    fireEvent.press(screen.getByLabelText("Hiển thị mật khẩu"));
    expect(password.props.secureTextEntry).toBe(false);
    fireEvent.press(screen.getByLabelText("Ẩn mật khẩu"));
    expect(password.props.secureTextEntry).toBe(true);
  });
});
