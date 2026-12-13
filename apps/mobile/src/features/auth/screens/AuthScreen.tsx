import { useState } from "react";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import { useAuth } from "../AuthContext";
import { LoginView } from "./LoginView";
import { RegisterView } from "./RegisterView";

type AuthMode = "login" | "register";

type AuthScreenProps = {
  mode: AuthMode;
  onSwitchMode: () => void;
  onBack?: () => void;
  onForgotPassword?: () => void;
  onRegisterSuccess?: () => void;
  passwordResetSuccess?: boolean;
  registerSuccess?: boolean;
};

const messages: Record<ApiErrorKind, string> = {
  validation_error: "Kiểm tra lại thông tin bạn đã nhập.",
  unauthorized: "Email hoặc mật khẩu không đúng.",
  conflict: "Email này đã được đăng ký. Hãy đăng nhập thay vì tạo tài khoản mới.",
  unavailable: "Dịch vụ tạm thời không khả dụng. Vui lòng thử lại.",
  server: "Máy chủ gặp sự cố. Vui lòng thử lại sau.",
  cancelled: "Yêu cầu đã bị hủy.",
  unexpected: "Không thể hoàn tất yêu cầu. Vui lòng thử lại."
};

function isValidEmail(value: string): boolean {
  return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value);
}

export function AuthScreen({ mode, onSwitchMode, onBack, onForgotPassword, onRegisterSuccess, passwordResetSuccess, registerSuccess }: AuthScreenProps) {
  const { login, register } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorKind, setErrorKind] = useState<ApiErrorKind | null>(null);
  const [emailError, setEmailError] = useState<string>();
  const [passwordError, setPasswordError] = useState<string>();
  const [confirmPasswordError, setConfirmPasswordError] = useState<string>();

  const isRegister = mode === "register";

  const submit = async () => {
    const normalizedEmail = email.trim().toLocaleLowerCase("en");
    const nextEmailError = isValidEmail(normalizedEmail) ? undefined : "Nhập email hợp lệ.";
    const nextPasswordError = password.length >= 8 ? undefined : "Mật khẩu cần ít nhất 8 ký tự.";
    const nextConfirmPasswordError = isRegister && password !== confirmPassword ? "Mật khẩu xác nhận chưa khớp." : undefined;
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);
    setConfirmPasswordError(nextConfirmPasswordError);
    setErrorKind(null);
    if (nextEmailError || nextPasswordError || nextConfirmPasswordError || (isRegister && !acceptedTerms)) return;

    setSubmitting(true);
    try {
      if (isRegister) {
        await register({
          email: normalizedEmail,
          password,
          ...(displayName.trim() ? { display_name: displayName.trim() } : {})
        });
        (onRegisterSuccess ?? onSwitchMode)();
      } else {
        await login({ email: normalizedEmail, password });
      }
    } catch (error) {
      setErrorKind(asApiClientError(error).kind);
    } finally {
      setSubmitting(false);
    }
  };

  if (!isRegister) {
    return (
      <LoginView
        email={email}
        emailError={emailError}
        errorMessage={errorKind ? messages[errorKind] : undefined}
        onEmailChange={setEmail}
        onForgotPassword={onForgotPassword}
        onPasswordChange={setPassword}
        onSubmit={() => void submit()}
        onSwitchMode={onSwitchMode}
        password={password}
        passwordError={passwordError}
        passwordResetSuccess={passwordResetSuccess}
        registerSuccess={registerSuccess}
        submitting={submitting}
      />
    );
  }

  return (
    <RegisterView
      acceptedTerms={acceptedTerms}
      confirmPassword={confirmPassword}
      confirmPasswordError={confirmPasswordError}
      displayName={displayName}
      email={email}
      emailError={emailError}
      errorMessage={errorKind ? messages[errorKind] : undefined}
      onBack={onBack}
      onConfirmPasswordChange={setConfirmPassword}
      onDisplayNameChange={setDisplayName}
      onEmailChange={setEmail}
      onPasswordChange={setPassword}
      onSubmit={() => void submit()}
      onSwitchMode={onSwitchMode}
      onToggleTerms={() => setAcceptedTerms((accepted) => !accepted)}
      password={password}
      passwordError={passwordError}
      submitting={submitting}
    />
  );
}
