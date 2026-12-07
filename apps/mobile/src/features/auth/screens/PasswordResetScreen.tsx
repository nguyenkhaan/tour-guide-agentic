import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { ChevronLeft, Info, LockKeyhole, Mail, MapPin } from "lucide-react-native";
import {
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import xuanHuongReset from "../../../../assets/auth/xuan-huong-reset.jpg";
import { asApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BackButton, TextField } from "../../../components/FormControls";
import { FrostedSurface } from "../../../components/FrostedSurface";
import { MonoLabel } from "../../../components/MonoLabel";
import { StepProgressBar } from "../../../components/StepProgressBar";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../AuthContext";
import type { AuthStackParamList } from "../AuthNavigator";
import { styles } from "./PasswordResetScreen.styles";

const steps = [
  {
    title: "Khôi phục tài khoản",
    description: "Nhập email đã đăng ký để nhận mã xác minh.",
    action: "Gửi mã xác minh"
  },
  {
    title: "Xác minh email",
    description: "Nếu email đã được đăng ký, bạn sẽ nhận được mã gồm 6 chữ số. Kiểm tra cả thư rác.",
    action: "Xác minh"
  },
  {
    title: "Đặt mật khẩu mới",
    description: "Tạo mật khẩu ít nhất 8 ký tự để bảo vệ tài khoản.",
    action: "Đổi mật khẩu"
  }
] as const;

const OTP_SLOTS = [0, 1, 2, 3, 4, 5] as const;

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
  const { title, description, action } = steps[step];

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

  const verifyOtp = async () => {
    setError("");
    if (!/^[0-9]{6}$/.test(otp)) {
      setError("Nhập đầy đủ 6 chữ số.");
      return;
    }
    setLoading(true);
    try {
      const { reset_token: token } = await api.verifyPasswordReset({ email, otp });
      setResetToken(token);
      setOtp("");
      setPassword("");
      setConfirmation("");
      setStep(2);
    } catch (cause) {
      const unauthorized = asApiClientError(cause).kind === "unauthorized";
      setError(
        unauthorized
          ? "Mã không đúng hoặc đã hết hạn. Hãy thử lại hoặc gửi mã mới."
          : "Không thể xác minh mã lúc này. Vui lòng thử lại."
      );
    } finally {
      setLoading(false);
    }
  };

  const confirmPassword = async () => {
    setError("");
    if (!resetToken) {
      setStep(1);
      setError("Phiên xác minh đã hết hạn. Hãy nhập mã mới.");
      return;
    }
    if (password.length < 8 || password.length > 256 || !password.trim()) {
      setError("Mật khẩu cần từ 8 đến 256 ký tự.");
      return;
    }
    if (password !== confirmation) {
      setError("Mật khẩu xác nhận chưa khớp.");
      return;
    }
    setLoading(true);
    try {
      await api.confirmPasswordReset({ email, reset_token: resetToken, password });
      setResetToken("");
      setPassword("");
      setConfirmation("");
      navigation.reset({ index: 0, routes: [{ name: "Login", params: { passwordResetSuccess: true } }] });
    } catch (cause) {
      const unauthorized = asApiClientError(cause).kind === "unauthorized";
      if (unauthorized) {
        setResetToken("");
        setStep(1);
      }
      setError(
        unauthorized
          ? "Phiên xác minh đã hết hạn. Hãy nhập mã mới."
          : "Không thể hoàn tất yêu cầu. Vui lòng thử lại."
      );
    } finally {
      setLoading(false);
    }
  };

  const submit = async () => {
    if (step === 0) return sendCode();
    if (step === 1) return verifyOtp();
    return confirmPassword();
  };

  const restart = () => {
    setError("");
    setOtp("");
    setResetToken("");
    setPassword("");
    setConfirmation("");
    setStep(0);
  };

  if (step === 0) {
    return (
      <View style={styles.glassRoot}>
        <StatusBar style="light" />
        <Image
          accessible={false}
          resizeMode="cover"
          source={xuanHuongReset}
          style={styles.backgroundImage}
        />
        <View pointerEvents="none" style={styles.scrim} />

        <SafeAreaView edges={["top", "bottom"]} style={styles.safeArea}>
          <KeyboardAvoidingView
            behavior={Platform.OS === "ios" ? "padding" : "height"}
            style={styles.keyboard}
          >
            <ScrollView
              contentContainerStyle={styles.scrollContent}
              keyboardShouldPersistTaps="handled"
              showsVerticalScrollIndicator={false}
            >
              <View style={styles.glassColumn}>
                <View style={styles.topBar}>
                  <View style={styles.brandLockup}>
                    <View importantForAccessibility="no" style={styles.brandBadge}>
                      <MapPin color={tokens.color.ink} size={16} strokeWidth={2} />
                    </View>
                    <Text style={styles.brandLabel}>Tour Guide</Text>
                  </View>

                  <FrostedSurface intensity="pill" style={styles.locationPill}>
                    <MapPin color={tokens.color.white} size={14} strokeWidth={2} />
                    <Text style={styles.locationText}>Hồ Xuân Hương · Đà Lạt</Text>
                  </FrostedSurface>
                </View>

                <View style={styles.glassHeroWrap}>
                  <Pressable
                    accessibilityLabel="Quay lại đăng nhập"
                    accessibilityRole="button"
                    disabled={loading}
                    hitSlop={8}
                    onPress={() => navigation.goBack()}
                    style={styles.glassBackWrap}
                  >
                    <FrostedSurface intensity="pill" style={styles.glassBackBtn}>
                      <ChevronLeft color={tokens.color.white} size={22} strokeWidth={2} />
                    </FrostedSurface>
                  </Pressable>
                  <Text style={styles.glassHeroTitle}>
                    Quên{"\n"}
                    <Text style={styles.glassHeroTitleBold}>mật khẩu?</Text>
                  </Text>
                </View>

                <FrostedSurface intensity="card" style={styles.glassCard}>
                  <View importantForAccessibility="no" style={styles.cardIcon}>
                    <LockKeyhole color={tokens.color.ink} size={20} strokeWidth={2} />
                  </View>
                  <Text accessibilityRole="header" style={styles.glassCardTitle}>
                    {title}
                  </Text>
                  <Text style={styles.glassCardSubtitle}>{description}</Text>

                  <TextField
                    autoCapitalize="none"
                    autoComplete="email"
                    autoCorrect={false}
                    editable={!loading}
                    hideLabel
                    keyboardType="email-address"
                    label="Email"
                    leadingIcon={
                      <Mail
                        color={email ? tokens.color.ink : tokens.color.faint}
                        size={18}
                        strokeWidth={1.9}
                      />
                    }
                    onChangeText={setEmail}
                    placeholder="ban@email.com"
                    surface="glass"
                    value={email}
                  />

                  {error ? (
                    <View accessibilityRole="alert" style={styles.errorBanner}>
                      <Text style={styles.errorBannerText}>{error}</Text>
                    </View>
                  ) : null}

                  <AppButton
                    disabled={loading}
                    label={action}
                    loading={loading}
                    onPress={() => void submit()}
                    style={styles.glassSubmit}
                    variant="lime"
                  />

                  <View style={styles.infoNoteRow}>
                    <Info color="rgba(255,255,255,0.9)" size={16} strokeWidth={1.9} />
                    <Text style={styles.infoNoteText}>
                      Nếu email đã được đăng ký, bạn sẽ nhận được mã gồm 6 chữ số. Kiểm tra cả thư rác.
                    </Text>
                  </View>

                  <Pressable
                    accessibilityRole="button"
                    disabled={loading}
                    hitSlop={8}
                    onPress={() => navigation.goBack()}
                    style={styles.backLoginWrap}
                  >
                    <Text style={styles.backLoginLink}>Quay lại đăng nhập</Text>
                  </Pressable>
                </FrostedSurface>
              </View>
            </ScrollView>
          </KeyboardAvoidingView>
        </SafeAreaView>
      </View>
    );
  }

  if (step === 1) {
    const otpReady = otp.length === 6;
    return (
      <AppScreen style={styles.ivoryScreen}>
        <StatusBar style="dark" />
        <View style={styles.stepsHeader}>
          <BackButton label="Quay lại đăng nhập" onPress={() => navigation.goBack()} />
          <View style={styles.progressWrap}>
            <StepProgressBar currentStep={2} totalSteps={3} />
          </View>
          <MonoLabel color={tokens.color.ink}>2 / 3</MonoLabel>
        </View>

        <Text style={styles.ivoryEmailLine}>Mã đã gửi tới {email}</Text>
        <Text accessibilityRole="header" style={styles.ivoryTitle}>
          <Text style={styles.ivoryTitleBold}>Xác minh</Text> email
        </Text>
        <Text style={styles.resendNote}>{description}</Text>

        <View style={styles.otpContainer}>
          <View pointerEvents="none" style={styles.otpRow}>
            {OTP_SLOTS.map((index) => {
              const digit = otp[index] ?? "";
              const active = index === Math.min(otp.length, 5);
              return (
                <View key={index} style={[styles.otpCell, active && styles.otpCellActive]}>
                  <Text style={styles.otpDigit}>{digit}</Text>
                </View>
              );
            })}
          </View>
          <TextInput
            accessibilityLabel="Mã xác minh"
            autoComplete="one-time-code"
            caretHidden
            editable={!loading}
            keyboardType="number-pad"
            maxLength={6}
            onChangeText={(value) => setOtp(value.replace(/[^0-9]/g, ""))}
            style={styles.otpHiddenInput}
            value={otp}
          />
        </View>

        <View style={styles.resendRow}>
          <Text style={styles.resendNote}>Chưa nhận được? </Text>
          <Pressable accessibilityRole="button" disabled={loading || seconds > 0} hitSlop={8} onPress={() => void sendCode()}>
            <Text style={[styles.resendLink, (loading || seconds > 0) && styles.resendLinkDisabled]}>Gửi lại mã</Text>
          </Pressable>
          {seconds > 0 ? <><Text style={styles.resendNote}> · </Text><MonoLabel>{`00:${String(seconds).padStart(2, "0")}`}</MonoLabel></> : null}
        </View>

        {error ? (
          <Text accessibilityRole="alert" style={styles.ivoryError}>
            {error}
          </Text>
        ) : null}

        <AppButton
          disabled={loading}
          label={action}
          loading={loading}
          onPress={() => void submit()}
          style={[styles.submitButton, !otpReady && styles.submitButtonIdle]}
          variant="primary"
        />
        <Pressable accessibilityRole="button" disabled={loading} hitSlop={8} onPress={restart} style={styles.changeEmail}>
          <Text style={styles.changeEmailText}>Thay đổi email</Text>
        </Pressable>
      </AppScreen>
    );
  }

  const ready = password.length >= 8 && confirmation.length > 0;
  return (
    <AppScreen style={styles.ivoryScreen}>
      <StatusBar style="dark" />
      <View style={styles.stepsHeader}>
        <BackButton label="Quay lại nhập mã" onPress={() => { setError(""); setStep(1); }} />
        <View style={styles.progressWrap}>
          <StepProgressBar currentStep={3} totalSteps={3} />
        </View>
        <MonoLabel color={tokens.color.ink}>3 / 3</MonoLabel>
      </View>

      <Text style={styles.ivoryEmailLine}>{email}</Text>
      <Text accessibilityRole="header" style={styles.ivoryTitle}>
        <Text style={styles.ivoryTitleBold}>Đặt mật khẩu</Text> mới
      </Text>
      <Text style={styles.resendNote}>{description}</Text>

      <View style={styles.formSection}>
        <TextField
          autoCapitalize="none"
          autoComplete="new-password"
          editable={!loading}
          hideLabel
          label="Mật khẩu mới"
          maxLength={256}
          onChangeText={setPassword}
          placeholder="Mật khẩu mới · ít nhất 8 ký tự"
          secureTextEntry
          value={password}
        />
        <TextField
          autoCapitalize="none"
          autoComplete="new-password"
          editable={!loading}
          hideLabel
          label="Xác nhận mật khẩu"
          maxLength={256}
          onChangeText={setConfirmation}
          placeholder="Nhập lại mật khẩu mới"
          secureTextEntry
          value={confirmation}
        />

        {error ? (
          <Text accessibilityRole="alert" style={styles.ivoryError}>
            {error}
          </Text>
        ) : null}

        <AppButton label={action} loading={loading} onPress={() => void submit()} style={[styles.submitButton, !ready && styles.submitButtonIdle]} variant="primary" />
        <Pressable accessibilityRole="button" disabled={loading} hitSlop={8} onPress={restart} style={styles.changeEmail}>
          <Text style={styles.changeEmailText}>Thay đổi email</Text>
        </Pressable>
      </View>
    </AppScreen>
  );
}
