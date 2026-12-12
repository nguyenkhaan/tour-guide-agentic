import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import {
  BackHandler,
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

import { asApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { TextField } from "../../../components/FormControls";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StepProgressBar } from "../../../components/StepProgressBar";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../AuthContext";
import type { AuthStackParamList } from "../AuthNavigator";
import { styles } from "./PasswordResetScreen.styles";

const OTP_SLOTS = [0, 1, 2, 3, 4, 5] as const;
const STEP_LABELS = ["Email", "Mã xác minh", "Mật khẩu mới"] as const;

/** 3-step password recovery matching AUTH-03, AUTH-04, AUTH-05 in docs/design/ui-redesign/01-auth.html. */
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

  useEffect(() => {
    if (!resendAt) return;
    const tick = () => setSeconds(Math.max(0, Math.ceil((resendAt - Date.now()) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [resendAt]);

  const handleStepBack = () => {
    if (loading) return;
    setError("");
    if (step === 2) {
      setStep(1);
      return;
    }
    if (step === 1) {
      setStep(0);
      return;
    }
    navigation.goBack();
  };

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (step > 0) {
        if (!loading) {
          setError("");
          setStep((current) => (current === 2 ? 1 : 0));
        }
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [step, loading]);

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

  const restart = () => {
    setError("");
    setOtp("");
    setResetToken("");
    setPassword("");
    setConfirmation("");
    setStep(0);
  };

  const otpReady = otp.length === 6;

  return (
    <SafeAreaView edges={["top", "bottom"]} style={styles.screen}>
      <StatusBar style="dark" />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={styles.keyboard}
      >
        <View style={styles.topbarWrap}>
          <ScreenHeader
            backLabel={step === 0 ? "Quay lại đăng nhập" : "Quay lại bước trước"}
            onBack={handleStepBack}
            title="Khôi phục tài khoản"
            variant="centered"
          />
        </View>

        <ScrollView
          contentContainerStyle={styles.body}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={styles.stepperBlock}>
            <StepProgressBar currentStep={step + 1} totalSteps={3} />
            <View style={styles.stepLabels}>
              {STEP_LABELS.map((label, index) => (
                <Text
                  key={label}
                  style={[styles.stepLabel, index === step && styles.stepLabelActive]}
                >
                  {label}
                </Text>
              ))}
            </View>
          </View>

          {step === 0 ? (
            <>
              <View importantForAccessibility="no" style={styles.iconTile}>
                <MaterialIcons color={tokens.color.roamBlue} name="mail" size={26} />
              </View>

              <View style={styles.headingBlock}>
                <Text accessibilityRole="header" style={styles.headline}>
                  Quên mật khẩu?
                </Text>
                <Text style={styles.description}>
                  Nhập email đã đăng ký để nhận mã xác minh.
                </Text>
              </View>

              <TextField
                autoCapitalize="none"
                autoComplete="email"
                autoCorrect={false}
                editable={!loading}
                error={error === "Nhập email hợp lệ." ? error : undefined}
                keyboardType="email-address"
                label="Email"
                leadingIcon={
                  <MaterialIcons
                    color={email ? tokens.color.ink : tokens.color.slateMuted}
                    name="mail"
                    size={20}
                  />
                }
                onChangeText={setEmail}
                placeholder="ban@email.com"
                value={email}
              />

              {error && error !== "Nhập email hợp lệ." ? (
                <View accessibilityRole="alert" style={styles.errorBanner}>
                  <MaterialIcons color={tokens.color.alertRed} name="error" size={20} />
                  <Text style={styles.errorBannerText}>{error}</Text>
                </View>
              ) : null}
            </>
          ) : null}

          {step === 1 ? (
            <>
              <View style={styles.headingBlock}>
                <Text accessibilityRole="header" style={styles.headline}>
                  Xác minh email
                </Text>
                <Text style={styles.description}>
                  Nếu <Text style={styles.emailBold}>{email}</Text> đã được đăng ký, bạn sẽ nhận được mã gồm 6 chữ số. Kiểm tra cả thư rác.
                </Text>
              </View>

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
                <View style={styles.resendLeft}>
                  <Text style={styles.resendNote}>Chưa nhận được? </Text>
                  <Pressable
                    accessibilityRole="button"
                    disabled={loading || seconds > 0}
                    hitSlop={8}
                    onPress={() => void sendCode()}
                  >
                    <Text style={[styles.link, (loading || seconds > 0) && styles.linkDisabled]}>
                      Gửi lại mã
                    </Text>
                  </Pressable>
                  {seconds > 0 ? (
                    <>
                      <Text style={styles.resendNote}> · </Text>
                      <MonoLabel>{`00:${String(seconds).padStart(2, "0")}`}</MonoLabel>
                    </>
                  ) : null}
                </View>
                <Pressable accessibilityRole="button" disabled={loading} hitSlop={8} onPress={restart}>
                  <Text style={styles.link}>Thay đổi email</Text>
                </Pressable>
              </View>

              {error ? (
                <View accessibilityRole="alert" style={styles.errorBanner}>
                  <MaterialIcons color={tokens.color.alertRed} name="error" size={20} />
                  <Text style={styles.errorBannerText}>{error}</Text>
                </View>
              ) : null}
            </>
          ) : null}

          {step === 2 ? (
            <>
              <View style={styles.headingBlock}>
                <Text accessibilityRole="header" style={styles.headline}>
                  Đặt mật khẩu mới
                </Text>
                <Text style={styles.description}>
                  Tạo mật khẩu ít nhất 8 ký tự để bảo vệ tài khoản.
                </Text>
              </View>

              <View style={styles.inputs}>
                <TextField
                  autoCapitalize="none"
                  autoComplete="new-password"
                  editable={!loading}
                  hint="Từ 8 đến 256 ký tự"
                  label="Mật khẩu mới"
                  leadingIcon={
                    <MaterialIcons
                      color={password ? tokens.color.ink : tokens.color.slateMuted}
                      name="lock"
                      size={20}
                    />
                  }
                  maxLength={256}
                  onChangeText={setPassword}
                  placeholder="Ít nhất 8 ký tự"
                  secureTextEntry
                  value={password}
                />
                <TextField
                  autoCapitalize="none"
                  autoComplete="new-password"
                  editable={!loading}
                  label="Xác nhận mật khẩu"
                  leadingIcon={
                    <MaterialIcons
                      color={confirmation ? tokens.color.ink : tokens.color.slateMuted}
                      name="lock"
                      size={20}
                    />
                  }
                  maxLength={256}
                  onChangeText={setConfirmation}
                  placeholder="Nhập lại mật khẩu mới"
                  secureTextEntry
                  value={confirmation}
                />
              </View>

              <View style={styles.infoBanner}>
                <MaterialIcons color={tokens.color.slate} name="info" size={20} />
                <Text style={styles.infoBannerText}>
                  Phiên xác minh có thời hạn. Nếu hết hạn, bạn sẽ được đưa về bước nhập mã.
                </Text>
              </View>

              {error ? (
                <View accessibilityRole="alert" style={styles.errorBanner}>
                  <MaterialIcons color={tokens.color.alertRed} name="error" size={20} />
                  <Text style={styles.errorBannerText}>{error}</Text>
                </View>
              ) : null}
            </>
          ) : null}
        </ScrollView>

        <View style={styles.dock}>
          {step === 0 ? (
            <>
              <AppButton
                disabled={loading}
                label="Gửi mã xác minh"
                loading={loading}
                onPress={() => void sendCode()}
                variant="primary"
              />
              <AppButton
                disabled={loading}
                label="Quay lại đăng nhập"
                onPress={() => navigation.goBack()}
                variant="text"
              />
            </>
          ) : null}

          {step === 1 ? (
            <>
              <AppButton
                disabled={loading}
                label="Xác minh"
                loading={loading}
                onPress={() => void verifyOtp()}
                style={!otpReady ? styles.idlePrimary : undefined}
                variant="primary"
              />
              {!otpReady ? (
                <Text style={styles.dockHint}>Nhập đầy đủ 6 chữ số để tiếp tục</Text>
              ) : null}
            </>
          ) : null}

          {step === 2 ? (
            <>
              <AppButton
                disabled={loading}
                label="Đổi mật khẩu"
                loading={loading}
                onPress={() => void confirmPassword()}
                variant="primary"
              />
              <AppButton
                disabled={loading}
                label="Quay lại nhập mã"
                onPress={() => {
                  setError("");
                  setStep(1);
                }}
                variant="text"
              />
            </>
          ) : null}
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
