import { useState } from "react";
import { Image, Pressable, Text, View } from "react-native";
import { Check, ChevronLeft, LockKeyhole, Mail, UserRound } from "lucide-react-native";

import appleLogo from "../../../../assets/auth/Apple_logo.webp";
import facebookLogo from "../../../../assets/auth/Facebook_logo.webp";
import googleLogo from "../../../../assets/auth/Google_logo.webp";
import loginHero from "../../../../assets/auth/login-hero.png";
import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { TextField } from "../../../components/FormControls";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../AuthContext";
import { styles } from "./AuthScreen.styles";

type AuthMode = "login" | "register";

type AuthScreenProps = {
  mode: AuthMode;
  onSwitchMode: () => void;
  onBack?: () => void;
  onForgotPassword?: () => void;
  passwordResetSuccess?: boolean;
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

export function AuthScreen({ mode, onSwitchMode, onBack, onForgotPassword, passwordResetSuccess }: AuthScreenProps) {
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
  const title = isRegister ? "Tạo tài khoản mới" : "Đăng nhập tài khoản";
  const submitLabel = isRegister ? "Đăng ký" : "Đăng nhập";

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
      {isRegister ? <RegisterHeader onBack={onBack} /> : <LoginHeader />}
      <View style={styles.form}>
        <View style={styles.heading}>
          <Text style={styles.title}>{title}</Text>
        </View>
        {!isRegister && passwordResetSuccess ? <Text accessibilityRole="alert" style={styles.success}>Đổi mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.</Text> : null}
        {isRegister ? <TextField autoCapitalize="words" label="Họ và tên" leadingIcon={<UserRound color={tokens.color.mutedStrong} size={21} />} onChangeText={setDisplayName} placeholder="Nhập họ và tên" testID="display-name-input" value={displayName} /> : null}
        <TextField
          autoCapitalize="none"
          autoComplete="email"
          autoCorrect={false}
          error={emailError}
          keyboardType="email-address"
          label="Email"
          leadingIcon={<Mail color={tokens.color.mutedStrong} size={21} />}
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
          leadingIcon={<LockKeyhole color={tokens.color.mutedStrong} size={21} />}
          onChangeText={setPassword}
          placeholder="Ít nhất 8 ký tự"
          secureTextEntry
          testID="password-input"
          value={password}
        />
        {isRegister ? (
          <>
            <TextField
              autoCapitalize="none"
              autoComplete="new-password"
              error={confirmPasswordError}
              label="Xác nhận mật khẩu"
              leadingIcon={<LockKeyhole color={tokens.color.mutedStrong} size={21} />}
              onChangeText={setConfirmPassword}
              placeholder="Nhập lại mật khẩu"
              secureTextEntry
              testID="confirm-password-input"
              value={confirmPassword}
            />
            <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: acceptedTerms }} onPress={() => setAcceptedTerms((accepted) => !accepted)} style={styles.termsRow} testID="terms-checkbox">
              <View style={[styles.checkbox, acceptedTerms && styles.checkboxChecked]}>{acceptedTerms ? <Check color={tokens.color.white} size={15} strokeWidth={3} /> : null}</View>
              <Text style={styles.termsText}>Tôi đồng ý với Điều khoản dịch vụ và Chính sách bảo mật</Text>
            </Pressable>
          </>
        ) : <Pressable accessibilityRole="button" onPress={onForgotPassword} style={styles.forgotButton}><Text style={styles.forgotText}>Quên mật khẩu?</Text></Pressable>}
        {errorKind ? <Text accessibilityRole="alert" style={styles.error}>{messages[errorKind]}</Text> : null}
        {isRegister && !acceptedTerms ? <Text style={styles.termsHint}>Bạn cần đồng ý điều khoản để tạo tài khoản.</Text> : null}
        <AppButton disabled={isRegister && !acceptedTerms} label={submitLabel} loading={submitting} onPress={() => void submit()} />
        {!isRegister ? <SocialLoginPlaceholder /> : null}
        <AppButton
          label={isRegister ? "Đã có tài khoản? Đăng nhập" : "Chưa có tài khoản? Đăng ký"}
          onPress={onSwitchMode}
          variant="soft"
        />
      </View>
    </AppScreen>
  );
}

function LoginHeader() {
  return (
    <View style={styles.loginHeader}>
      <View style={styles.brandRow}><Text style={styles.brandText}>TourGuide Agent</Text></View>
      <Image accessibilityLabel="Minh họa phong cảnh" resizeMode="cover" source={loginHero} style={styles.heroArtwork} />
    </View>
  );
}

function RegisterHeader({ onBack }: { onBack?: () => void }) {
  return (
    <>
      <View style={styles.registerNav}><Pressable accessibilityLabel="Quay lại đăng nhập" accessibilityRole="button" hitSlop={8} onPress={onBack ?? (() => undefined)}><ChevronLeft color={tokens.color.mutedDark} size={25} /></Pressable><Text style={styles.registerNavTitle}>Đăng ký</Text><View style={styles.navSpacer} /></View>
    </>
  );
}

function SocialLoginPlaceholder() {
  return (
    <View style={styles.socialSection}>
      <View style={styles.dividerRow}><View style={styles.divider} /><Text style={styles.dividerText}>Hoặc tiếp tục với</Text><View style={styles.divider} /></View>
      <View style={styles.socialRow}>
        <Pressable accessibilityLabel="Đăng nhập với Google" accessibilityRole="button" onPress={() => undefined} style={styles.socialButton}><Image resizeMode="contain" source={googleLogo} style={styles.socialLogo} /></Pressable>
        <Pressable accessibilityLabel="Đăng nhập với Apple" accessibilityRole="button" onPress={() => undefined} style={styles.socialButton}><Image resizeMode="contain" source={appleLogo} style={styles.socialLogo} /></Pressable>
        <Pressable accessibilityLabel="Đăng nhập với Facebook" accessibilityRole="button" onPress={() => undefined} style={styles.socialButton}><Image resizeMode="contain" source={facebookLogo} style={styles.socialLogo} /></Pressable>
      </View>
    </View>
  );
}
