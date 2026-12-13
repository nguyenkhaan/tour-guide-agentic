import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { StatusBar } from "expo-status-bar";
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

/** Login screen matching AUTH-01 and AUTH-01b in docs/design/ui-redesign/01-auth.html. */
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

  const compactHero = Boolean(successMessage || errorMessage);

  return (
    <View style={styles.root}>
      <StatusBar style="light" />
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={styles.keyboard}
      >
        <ScrollView
          bounces={false}
          contentContainerStyle={styles.scrollContent}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={[styles.hero, compactHero && styles.heroCompact]}>
            <Image
              accessible={false}
              resizeMode="cover"
              source={langbiangLogin}
              style={styles.heroImage}
            />
            <View pointerEvents="none" style={styles.heroScrim} />
            <SafeAreaView edges={["top"]} style={styles.heroSafe}>
              {!compactHero ? (
                <View style={styles.locationRow}>
                  <View style={styles.locationPill}>
                    <MaterialIcons color={tokens.color.white} name="location-on" size={14} />
                    <Text style={styles.locationText}>Đại Lãnh - Đà Lạt</Text>
                  </View>
                </View>
              ) : null}

              <View style={styles.brandBlock}>
                {!compactHero ? (
                  <View importantForAccessibility="no" style={styles.brandMark}>
                    <MaterialIcons color={tokens.color.white} name="explore" size={24} />
                  </View>
                ) : null}
                <Text style={styles.brandTitle}>TGA Lang Thang</Text>
                {!compactHero ? (
                  <Text style={styles.brandSubtitle}>Trợ lý du lịch gia đình</Text>
                ) : null}
              </View>
            </SafeAreaView>
          </View>

          <SafeAreaView edges={["bottom"]} style={styles.sheet}>
            {!compactHero ? (
              <View style={styles.sheetHeader}>
                <Text accessibilityRole="header" style={styles.sheetTitle}>
                  Chào mừng trở lại
                </Text>
                <Text style={styles.sheetSubtitle}>
                  Đăng nhập để xem chuyến đi của bạn.
                </Text>
              </View>
            ) : null}

            {successMessage ? (
              <View accessibilityRole="alert" style={styles.successBanner}>
                <MaterialIcons color={tokens.color.verifiedGreen} name="check-circle" size={20} />
                <Text style={styles.bannerText}>{successMessage}</Text>
              </View>
            ) : null}

            {errorMessage ? (
              <View accessibilityRole="alert" style={styles.errorBanner}>
                <MaterialIcons color={tokens.color.alertRed} name="error" size={20} />
                <View style={styles.bannerCopy}>
                  <Text style={styles.errorBannerTitle}>Chưa đăng nhập được</Text>
                  <Text style={styles.bannerText}>{errorMessage}</Text>
                </View>
              </View>
            ) : null}

            <View style={styles.inputs}>
              <TextField
                autoCapitalize="none"
                autoComplete="email"
                autoCorrect={false}
                error={emailError}
                keyboardType="email-address"
                label="Email"
                leadingIcon={
                  <MaterialIcons
                    color={email ? tokens.color.ink : tokens.color.slateMuted}
                    name="mail"
                    size={20}
                  />
                }
                onChangeText={onEmailChange}
                placeholder="ban@email.com"
                testID="email-input"
                value={email}
              />
              <TextField
                autoCapitalize="none"
                autoComplete="current-password"
                error={passwordError}
                label="Mật khẩu"
                leadingIcon={
                  <MaterialIcons
                    color={password ? tokens.color.ink : tokens.color.slateMuted}
                    name="lock"
                    size={20}
                  />
                }
                onChangeText={onPasswordChange}
                placeholder="Ít nhất 8 ký tự"
                secureTextEntry
                testID="password-input"
                value={password}
              />
            </View>

            <View style={styles.forgotRow}>
              <Pressable
                accessibilityRole="button"
                hitSlop={8}
                onPress={onForgotPassword}
                style={styles.forgotHit}
              >
                <Text style={styles.forgotLink}>Quên mật khẩu?</Text>
              </Pressable>
            </View>

            <AppButton
              accessibilityLabel="Đăng nhập"
              label={submitting ? "Đang đăng nhập…" : "Đăng nhập"}
              loading={submitting}
              onPress={onSubmit}
              variant="primary"
            />

            <Pressable
              accessibilityRole="button"
              hitSlop={8}
              onPress={onSwitchMode}
              style={styles.switchHit}
            >
              <Text style={styles.switchPrompt}>
                Chưa có tài khoản? <Text style={styles.switchAction}>Đăng ký</Text>
              </Text>
            </Pressable>

            <Text selectable style={styles.demoAccount}>
              Tài khoản demo số 1: nguyenkhaan@gmail.com | password: cloudian123
            </Text>
            <Text selectable style={styles.demoAccount}>
              Tài khoản demo số 2: 24520059@gm.uit.edu.vn | password: cloudian123!
            </Text>
          </SafeAreaView>
        </ScrollView>
      </KeyboardAvoidingView>
    </View>
  );
}
