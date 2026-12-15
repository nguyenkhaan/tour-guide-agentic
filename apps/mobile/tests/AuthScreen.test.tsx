import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { AuthApi, AuthTokens } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AuthNavigator } from "../src/features/auth/AuthNavigator";
import { AuthScreen } from "../src/features/auth/screens/AuthScreen";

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
    refresh: jest.fn(),
    logout: jest.fn()
  };
}

describe("Onboarding & AuthScreen (01-auth.html)", () => {
  it("walks OB-01..04 onboarding and routes directly to Login or Register without API calls", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthNavigator /></AuthProvider>);

    expect(screen.getByTestId("onboarding-screen")).toBeTruthy();
    expect(screen.getByText(/LANG THANG ĐÂU CŨNG CÓ/)).toBeTruthy();
    expect(screen.getByText("LANG THANG")).toBeTruthy();

    fireEvent.press(screen.getByTestId("onboarding-start-btn"));
    expect(screen.getByText(/LỊCH TRÌNH/)).toBeTruthy();

    fireEvent.press(screen.getByTestId("onboarding-skip-btn-1"));
    expect(screen.getByText(/GẶP SỰ CỐ\?/)).toBeTruthy();

    fireEvent.press(screen.getByTestId("onboarding-register-btn"));
    expect(await screen.findByTestId("display-name-input")).toBeTruthy();

    fireEvent.press(screen.getByTestId("register-back-btn"));
    expect(await screen.findByText("Chào mừng trở lại")).toBeTruthy();
    expect(api.login).not.toHaveBeenCalled();
    expect(api.register).not.toHaveBeenCalled();
  });

  it("lets users jump straight from OB-01 splash to Login", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthNavigator /></AuthProvider>);

    fireEvent.press(screen.getByTestId("onboarding-login-link"));
    expect(await screen.findByText("Chào mừng trở lại")).toBeTruthy();
  });

  it("recovers an account through separate OTP and password steps and returns to login", async () => {
    const resetCredential = "synthetic-reset-token";
    const api = {
      ...createApi(),
      requestPasswordReset: jest.fn().mockResolvedValue(undefined),
      verifyPasswordReset: jest.fn().mockResolvedValue({ reset_token: resetCredential }),
      confirmPasswordReset: jest.fn().mockResolvedValue(undefined)
    };
    render(<AuthProvider api={api}><AuthNavigator initialRouteName="Login" /></AuthProvider>);
    fireEvent.press(screen.getByText("Quên mật khẩu?"));
    fireEvent.changeText(await screen.findByLabelText("Email"), "TRAVELER@EXAMPLE.COM");
    fireEvent.press(screen.getByText("Gửi mã xác minh"));
    await screen.findByLabelText("Mã xác minh");
    expect(api.requestPasswordReset).toHaveBeenCalledWith({ email: "traveler@example.com" });
    expect(screen.queryByLabelText("Mật khẩu mới")).toBeNull();

    fireEvent.changeText(screen.getByLabelText("Mã xác minh"), "123456");
    fireEvent.press(screen.getByRole("button", { name: "Xác minh" }));
    await screen.findByLabelText("Mật khẩu mới");
    expect(api.verifyPasswordReset).toHaveBeenCalledWith({ email: "traveler@example.com", otp: "123456" });
    expect(api.confirmPasswordReset).not.toHaveBeenCalled();

    fireEvent.changeText(screen.getByLabelText("Mật khẩu mới"), "new-test-password");
    fireEvent.changeText(screen.getByLabelText("Xác nhận mật khẩu"), "other-password");
    fireEvent.press(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    expect(screen.getByText("Mật khẩu xác nhận chưa khớp.")).toBeTruthy();
    expect(api.confirmPasswordReset).not.toHaveBeenCalled();

    fireEvent.changeText(screen.getByLabelText("Xác nhận mật khẩu"), "new-test-password");
    fireEvent.press(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    await screen.findByText("Đổi mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.");
    expect(api.confirmPasswordReset).toHaveBeenCalledWith({
      email: "traveler@example.com", reset_token: resetCredential, password: "new-test-password"
    });
  });

  it("stays on the OTP step when verification fails", async () => {
    const api = {
      ...createApi(),
      requestPasswordReset: jest.fn().mockResolvedValue(undefined),
      verifyPasswordReset: jest.fn().mockRejectedValue(
        new ApiClientError("unauthorized", "Invalid code", 401)
      ),
      confirmPasswordReset: jest.fn()
    };
    render(<AuthProvider api={api}><AuthNavigator initialRouteName="Login" /></AuthProvider>);
    fireEvent.press(screen.getByText("Quên mật khẩu?"));
    fireEvent.changeText(await screen.findByLabelText("Email"), "traveler@example.com");
    fireEvent.press(screen.getByText("Gửi mã xác minh"));
    await screen.findByLabelText("Mã xác minh");

    fireEvent.changeText(screen.getByLabelText("Mã xác minh"), "000000");
    fireEvent.press(screen.getByRole("button", { name: "Xác minh" }));
    await screen.findByText("Mã không đúng hoặc đã hết hạn. Hãy thử lại hoặc gửi mã mới.");
    expect(screen.queryByLabelText("Mật khẩu mới")).toBeNull();
    expect(api.confirmPasswordReset).not.toHaveBeenCalled();
  });

  it("renders the AUTH-01 / AUTH-01b Lang Thang layout and routes switch/forgot actions", () => {
    const api = createApi();
    const onSwitchMode = jest.fn();
    const onForgotPassword = jest.fn();
    render(
      <AuthProvider api={api}>
        <AuthScreen
          mode="login"
          onForgotPassword={onForgotPassword}
          onSwitchMode={onSwitchMode}
          passwordResetSuccess
        />
      </AuthProvider>
    );

    expect(screen.getByText("TGA Lang Thang")).toBeTruthy();
    expect(screen.getByText("Đổi mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.")).toBeTruthy();
    expect(screen.getByText(/Tài khoản demo số 2: 24520059@gm.uit.edu.vn/)).toBeTruthy();
    expect(screen.queryByText("Hoặc tiếp tục với")).toBeNull();

    fireEvent.press(screen.getByText(/Chưa có tài khoản\?/));
    expect(onSwitchMode).toHaveBeenCalledTimes(1);

    fireEvent.press(screen.getByText("Quên mật khẩu?"));
    expect(onForgotPassword).toHaveBeenCalledTimes(1);
  });

  it("validates login fields before calling the API", () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthScreen mode="login" onSwitchMode={jest.fn()} /></AuthProvider>);

    fireEvent.press(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(screen.getByText("Nhập email hợp lệ.")).toBeTruthy();
    expect(screen.getByText("Mật khẩu cần ít nhất 8 ký tự.")).toBeTruthy();
    expect(api.login).not.toHaveBeenCalled();
  });

  it("submits normalized login input", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthScreen mode="login" onSwitchMode={jest.fn()} /></AuthProvider>);

    fireEvent.changeText(screen.getByTestId("email-input"), " TRAVELER@EXAMPLE.COM ");
    fireEvent.changeText(screen.getByTestId("password-input"), "safe-password");
    fireEvent.press(screen.getByRole("button", { name: "Đăng nhập" }));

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

  it("shows registration success and routes back to LoginScreen without auto-logging in", async () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthNavigator initialRouteName="Login" /></AuthProvider>);

    fireEvent.press(screen.getByText(/Chưa có tài khoản\?/));
    fireEvent.changeText(await screen.findByTestId("display-name-input"), "Nguyen Van A");
    fireEvent.changeText(screen.getByTestId("email-input"), "NEWUSER@EXAMPLE.COM");
    fireEvent.changeText(screen.getByTestId("password-input"), "safe-password");
    fireEvent.changeText(screen.getByTestId("confirm-password-input"), "safe-password");
    fireEvent.press(screen.getByTestId("terms-checkbox"));
    fireEvent.press(screen.getByRole("button", { name: "Đăng ký" }));

    await screen.findByText("Đăng ký thành công. Hãy đăng nhập để tiếp tục.");
    expect(api.register).toHaveBeenCalledWith({
      email: "newuser@example.com",
      password: "safe-password",
      display_name: "Nguyen Van A"
    });
    expect(screen.getByRole("button", { name: "Đăng nhập" })).toBeTruthy();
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

  it("opens Terms and Privacy Policy modals without toggling acceptance checkbox", () => {
    const api = createApi();
    render(<AuthProvider api={api}><AuthScreen mode="register" onSwitchMode={jest.fn()} /></AuthProvider>);

    const checkbox = screen.getByTestId("terms-checkbox");
    expect(checkbox.props.accessibilityState.checked).toBe(false);

    fireEvent.press(screen.getByTestId("terms-link"));
    expect(screen.getByTestId("legal-modal")).toBeTruthy();
    expect(screen.getByText("Điều khoản sử dụng")).toBeTruthy();
    expect(screen.getByTestId("terms-checkbox").props.accessibilityState.checked).toBe(false);

    fireEvent.press(screen.getByTestId("legal-modal-close"));
    expect(screen.queryByTestId("legal-modal")).toBeNull();

    fireEvent.press(screen.getByTestId("privacy-link"));
    expect(screen.getByText("Chính sách quyền riêng tư")).toBeTruthy();
    expect(screen.getByTestId("terms-checkbox").props.accessibilityState.checked).toBe(false);
  });
});
