import { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { ChevronLeft, KeyRound, LockKeyhole, Mail } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { TextField } from "../../../components/FormControls";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../AuthContext";
import type { AuthStackParamList } from "../AuthNavigator";
import { styles } from "./AuthScreen.styles";

const steps = [
  { title: "Quên mật khẩu?", description: "Nhập email đã đăng ký để nhận mã xác minh.", Icon: Mail, action: "Gửi mã xác minh" },
  { title: "Xác minh email", description: "Nếu email đã được đăng ký, bạn sẽ nhận được mã gồm 6 chữ số. Kiểm tra cả thư rác.", Icon: KeyRound, action: "Xác minh" },
  { title: "Đặt mật khẩu mới", description: "Tạo mật khẩu ít nhất 8 ký tự để bảo vệ tài khoản.", Icon: LockKeyhole, action: "Đổi mật khẩu" }
] as const;

export function PasswordResetScreen({ navigation }: NativeStackScreenProps<AuthStackParamList, "PasswordReset">) {
  const { api } = useAuth();
  const [step, setStep] = useState<0 | 1 | 2>(0);
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [resendAt, setResendAt] = useState(0);
  const [seconds, setSeconds] = useState(0);
  const { title, description, Icon, action } = steps[step];

  useEffect(() => {
    if (!resendAt) return;
    const tick = () => setSeconds(Math.max(0, Math.ceil((resendAt - Date.now()) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [resendAt]);

  const sendCode = async () => {
    const normalized = email.trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(normalized) || normalized.length > 320) {
      setError("Nhập email hợp lệ.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      await api.requestPasswordReset({ email: normalized });
      setEmail(normalized);
      setOtp("");
      setSeconds(60);
      setResendAt(Date.now() + 60_000);
      setStep(1);
    } catch {
      setError("Không thể gửi mã lúc này. Vui lòng thử lại.");
    } finally {
      setLoading(false);
    }
  };

  const submit = async () => {
    if (step === 0) return sendCode();
    setError("");
    if (step === 1 && !/^[0-9]{6}$/.test(otp)) {
      setError("Nhập đầy đủ 6 chữ số.");
      return;
    }
    if (step === 2 && (password.length < 8 || password.length > 256 || !password.trim())) {
      setError("Mật khẩu cần từ 8 đến 256 ký tự.");
      return;
    }
    if (step === 2 && password !== confirmation) {
      setError("Mật khẩu xác nhận chưa khớp.");
      return;
    }
    setLoading(true);
    try {
      if (step === 1) {
        const response = await api.verifyPasswordReset({ email, otp });
        setResetToken(response.reset_token);
        setOtp("");
        setStep(2);
      } else {
        await api.confirmPasswordReset({ email, reset_token: resetToken, password });
        setResetToken("");
        setPassword("");
        setConfirmation("");
        navigation.reset({ index: 0, routes: [{ name: "Login", params: { passwordResetSuccess: true } }] });
      }
    } catch (cause) {
      const unauthorized = asApiClientError(cause).kind === "unauthorized";
      setError(unauthorized
        ? step === 1 ? "Mã không đúng hoặc đã hết hạn. Hãy thử lại hoặc gửi mã mới." : "Phiên xác minh đã hết hạn. Hãy yêu cầu mã mới."
        : "Không thể hoàn tất yêu cầu. Vui lòng thử lại.");
    } finally {
      setLoading(false);
    }
  };

  const restart = () => {
    setError("");
    setOtp("");
    setResetToken("");
    setPassword("");
    setConfirmation("");
    setStep(0);
  };

  return (
    <AppScreen style={styles.content}>
      <View style={styles.registerNav}>
        <Pressable accessibilityLabel="Quay lại đăng nhập" accessibilityRole="button" hitSlop={8} disabled={loading} onPress={() => navigation.goBack()}>
          <ChevronLeft color={tokens.color.mutedDark} size={25} />
        </Pressable>
        <Text style={styles.registerNavTitle}>Khôi phục tài khoản</Text>
        <View style={styles.navSpacer} />
      </View>
      <View style={styles.form}>
        <View style={styles.registerIcon}><Icon color={tokens.color.primary} size={25} /></View>
        <View style={styles.heading}>
          <Text style={styles.forgotText}>Bước {step + 1}/3</Text>
          <Text style={styles.title}>{title}</Text>
          <Text style={styles.subtitle}>{description}</Text>
        </View>
        {step === 0 ? <TextField autoCapitalize="none" autoComplete="email" autoCorrect={false} editable={!loading} keyboardType="email-address" label="Email" leadingIcon={<Mail color={tokens.color.mutedStrong} size={21} />} onChangeText={setEmail} placeholder="ban@example.com" value={email} /> : null}
        {step === 1 ? <>
          <Text style={styles.forgotText}>{email}</Text>
          <TextField autoComplete="one-time-code" editable={!loading} keyboardType="number-pad" label="Mã xác minh" maxLength={6} onChangeText={(value) => setOtp(value.replace(/[^0-9]/g, ""))} placeholder="000000" value={otp} />
        </> : null}
        {step === 2 ? <>
          <TextField autoCapitalize="none" autoComplete="new-password" editable={!loading} label="Mật khẩu mới" maxLength={256} onChangeText={setPassword} placeholder="Ít nhất 8 ký tự" secureTextEntry value={password} />
          <TextField autoCapitalize="none" autoComplete="new-password" editable={!loading} label="Xác nhận mật khẩu" maxLength={256} onChangeText={setConfirmation} placeholder="Nhập lại mật khẩu mới" secureTextEntry value={confirmation} />
        </> : null}
        {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
        <AppButton disabled={loading} label={action} loading={loading} onPress={() => void submit()} />
        {step === 1 ? <AppButton disabled={loading || seconds > 0} label={seconds > 0 ? `Gửi lại mã sau ${seconds}s` : "Gửi lại mã"} onPress={() => void sendCode()} variant="soft" /> : null}
        {step !== 0 ? <AppButton disabled={loading} label={step === 1 ? "Thay đổi email" : "Yêu cầu mã mới"} onPress={restart} variant="soft" /> : null}
      </View>
    </AppScreen>
  );
}
