import { StatusBar } from "expo-status-bar";
import { ArrowRight, LockKeyhole, Mail, MapPin } from "lucide-react-native";
import {
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import langbiangLogin from "../../../../assets/auth/langbiang-login.jpg";
import { AppButton } from "../../../components/AppButton";
import { TextField } from "../../../components/FormControls";
import { FrostedSurface } from "../../../components/FrostedSurface";
import { tokens } from "../../../theme/tokens";
import { styles } from "./LoginView.styles";

type LoginViewProps = {
  email: string;
  password: string;
  emailError?: string;
  passwordError?: string;
  errorMessage?: string;
  passwordResetSuccess?: boolean;
  registerSuccess?: boolean;
  submitting: boolean;
  onEmailChange: (value: string) => void;
  onPasswordChange: (value: string) => void;
  onSubmit: () => void;
  onSwitchMode: () => void;
  onForgotPassword?: () => void;
};

export function LoginView({
  email,
  password,
  emailError,
  passwordError,
  errorMessage,
  passwordResetSuccess,
  registerSuccess,
  submitting,
  onEmailChange,
  onPasswordChange,
  onSubmit,
  onSwitchMode,
  onForgotPassword
}: LoginViewProps) {
  const successMessage = registerSuccess
    ? "Đăng ký thành công. Hãy đăng nhập để tiếp tục."
    : passwordResetSuccess
      ? "Đổi mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới."
      : undefined;

  return (
    <View style={styles.root}>
      <StatusBar style="light" />
      <Image
        accessible={false}
        resizeMode="cover"
        source={langbiangLogin}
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
            <View style={styles.column}>
              <View style={styles.topBar}>
                <View style={styles.brandLockup}>
                  <View importantForAccessibility="no" style={styles.brandBadge}>
                    <MapPin color={tokens.color.ink} size={16} strokeWidth={2} />
                  </View>
                  <Text style={styles.brandLabel}>Tour Guide</Text>
                </View>

                <FrostedSurface intensity="pill" style={styles.locationPill}>
                  <MapPin color={tokens.color.white} size={14} strokeWidth={2} />
                  <Text style={styles.locationText}>Langbiang · Đà Lạt</Text>
                </FrostedSurface>
              </View>

              <View style={styles.heroWrap}>
                <Text style={styles.heroTitle}>
                  Hành trình của bạn{"\n"}
                  <Text style={styles.heroTitleBold}>bắt đầu từ đây</Text>
                </Text>
              </View>

              <FrostedSurface intensity="card" style={styles.glassCard}>
                <Text accessibilityRole="header" style={styles.cardTitle}>
                  Đăng nhập
                </Text>
                <Text style={styles.cardSubtitle}>
                  Tiếp tục hành trình Đà Lạt, Nha Trang
                </Text>

                {successMessage ? (
                  <View accessibilityRole="alert" style={styles.successBanner}>
                    <Text style={styles.successText}>{successMessage}</Text>
                  </View>
                ) : null}

                <View style={styles.inputs}>
                  <TextField
                    autoCapitalize="none"
                    autoComplete="email"
                    autoCorrect={false}
                    error={emailError}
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
                    onChangeText={onEmailChange}
                    placeholder="ban@email.com"
                    surface="glass"
                    testID="email-input"
                    value={email}
                  />
                  <TextField
                    autoCapitalize="none"
                    autoComplete="current-password"
                    error={passwordError}
                    hideLabel
                    label="Mật khẩu"
                    leadingIcon={
                      <LockKeyhole
                        color={password ? tokens.color.ink : tokens.color.faint}
                        size={18}
                        strokeWidth={1.9}
                      />
                    }
                    onChangeText={onPasswordChange}
                    placeholder="Ít nhất 8 ký tự"
                    secureTextEntry
                    surface="glass"
                    testID="password-input"
                    value={password}
                  />
                </View>

                <View style={styles.linksRow}>
                  <Pressable
                    accessibilityRole="button"
                    hitSlop={6}
                    onPress={onSwitchMode}
                    style={styles.linkHit}
                  >
                    <Text style={styles.switchPrompt}>
                      Chưa có tài khoản? <Text style={styles.switchAction}>Đăng ký</Text>
                    </Text>
                  </Pressable>

                  <Pressable
                    accessibilityRole="button"
                    hitSlop={6}
                    onPress={onForgotPassword}
                    style={styles.linkHit}
                  >
                    <Text style={styles.forgotLink}>Quên mật khẩu?</Text>
                  </Pressable>
                </View>

                {errorMessage ? (
                  <View accessibilityRole="alert" style={styles.errorBanner}>
                    <Text style={styles.errorBannerText}>{errorMessage}</Text>
                  </View>
                ) : null}

                <AppButton
                  label="Đăng nhập"
                  loading={submitting}
                  onPress={onSubmit}
                  trailingIcon={ArrowRight}
                  variant="lime"
                />

                <Text selectable style={styles.demoAccountText}>
                  Tài khoản Demo: 24520059@gm.uit.edu.vn | cloudian123!
                </Text>
              </FrostedSurface>
            </View>
          </ScrollView>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </View>
  );
}

