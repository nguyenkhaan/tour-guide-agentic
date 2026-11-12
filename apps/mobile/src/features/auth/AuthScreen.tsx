import { useState } from "react";
import { Text, View } from "react-native";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { TextField } from "../../components/FormControls";
import { useAuth } from "./AuthContext";
import { styles } from "./AuthScreen.styles";

type AuthMode = "login" | "register";

type AuthScreenProps = {
  mode: AuthMode;
  onSwitchMode: () => void;
};

const messages: Record<ApiErrorKind, string> = {
  validation_error: "Kiểm tra lại thông tin bạn đã nhập.",
  unauthorized: "Email hoặc mật khẩu không đúng.",
  conflict: "Email này đã được đăng ký. Hãy đăng nhập thay vì tạo tài khoản mới.",
  unavailable: "Dịch vụ tạm thời không khả dụng. Vui lòng thử lại.",
  server: "Máy chủ gặp sự cố. Vui lòng thử lại sau.",
  unexpected: "Không thể hoàn tất yêu cầu. Vui lòng thử lại."
};

function isValidEmail(value: string): boolean {
  return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value);
}

export function AuthScreen({ mode, onSwitchMode }: AuthScreenProps) {
  const { login, register } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorKind, setErrorKind] = useState<ApiErrorKind | null>(null);
  const [emailError, setEmailError] = useState<string>();
  const [passwordError, setPasswordError] = useState<string>();

  const isRegister = mode === "register";
  const title = isRegister ? "Tạo tài khoản" : "Chào mừng trở lại";
  const submitLabel = isRegister ? "Đăng ký" : "Đăng nhập";

  const submit = async () => {
    const normalizedEmail = email.trim().toLocaleLowerCase("en");
    const nextEmailError = isValidEmail(normalizedEmail) ? undefined : "Nhập email hợp lệ.";
    const nextPasswordError = password.length >= 8 ? undefined : "Mật khẩu cần ít nhất 8 ký tự.";
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);
    setErrorKind(null);
    if (nextEmailError || nextPasswordError) return;

    setSubmitting(true);
    try {
      if (isRegister) {
        await register({
          email: normalizedEmail,
          password,
          ...(displayName.trim() ? { display_name: displayName.trim() } : {})
        });
      } else {
        await login({ email: normalizedEmail, password });
      }
    } catch (error) {
      setErrorKind(asApiClientError(error).kind);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppScreen style={styles.content}>
      <View style={styles.hero}>
        <Text style={styles.eyebrow}>TOUR GUIDE</Text>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.subtitle}>
          {isRegister ? "Lưu hành trình và tiếp tục kế hoạch của bạn trên thiết bị này." : "Đăng nhập để tiếp tục hành trình của bạn."}
        </Text>
      </View>
      <View style={styles.form}>
        {isRegister ? (
          <TextField
            autoCapitalize="words"
            label="Tên hiển thị"
            onChangeText={setDisplayName}
            placeholder="Tên của bạn"
            testID="display-name-input"
            value={displayName}
          />
        ) : null}
        <TextField
          autoCapitalize="none"
          autoComplete="email"
          autoCorrect={false}
          error={emailError}
          keyboardType="email-address"
          label="Email"
          onChangeText={setEmail}
          placeholder="ban@example.com"
          testID="email-input"
          value={email}
        />
        <TextField
          autoCapitalize="none"
          autoComplete={isRegister ? "new-password" : "current-password"}
          error={passwordError}
          label="Mật khẩu"
          onChangeText={setPassword}
          placeholder="Ít nhất 8 ký tự"
          secureTextEntry
          testID="password-input"
          value={password}
        />
        {errorKind ? <Text accessibilityRole="alert" style={styles.error}>{messages[errorKind]}</Text> : null}
        <AppButton label={submitLabel} loading={submitting} onPress={() => void submit()} />
        <AppButton
          label={isRegister ? "Đã có tài khoản? Đăng nhập" : "Chưa có tài khoản? Đăng ký"}
          onPress={onSwitchMode}
          variant="outline"
        />
      </View>
    </AppScreen>
  );
}
