import { StatusBar } from "expo-status-bar";
import { Check, LockKeyhole, Mail, MapPin, UserRound } from "lucide-react-native";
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

import tuyenLamRegister from "../../../../assets/auth/tuyen-lam-register.jpg";
import { AppButton } from "../../../components/AppButton";
import { TextField } from "../../../components/FormControls";
import { FrostedSurface } from "../../../components/FrostedSurface";
import { tokens } from "../../../theme/tokens";
import { styles } from "./RegisterView.styles";

type RegisterViewProps = {
  displayName: string;
  email: string;
  password: string;
  confirmPassword: string;
  acceptedTerms: boolean;
  emailError?: string;
  passwordError?: string;
  confirmPasswordError?: string;
  errorMessage?: string;
  submitting: boolean;
  onDisplayNameChange: (value: string) => void;
  onEmailChange: (value: string) => void;
  onPasswordChange: (value: string) => void;
  onConfirmPasswordChange: (value: string) => void;
  onToggleTerms: () => void;
  onSubmit: () => void;
  onSwitchMode: () => void;
};

export function RegisterView({
  displayName,
  email,
  password,
  confirmPassword,
  acceptedTerms,
  emailError,
  passwordError,
  confirmPasswordError,
  errorMessage,
  submitting,
  onDisplayNameChange,
  onEmailChange,
  onPasswordChange,
  onConfirmPasswordChange,
  onToggleTerms,
  onSubmit,
  onSwitchMode
}: RegisterViewProps) {
  return (
    <View style={styles.root}>
      <StatusBar style="light" />
      <Image
        accessible={false}
        resizeMode="cover"
        source={tuyenLamRegister}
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
                  <Text style={styles.locationText}>Hồ Tuyền Lâm · Đà Lạt</Text>
                </FrostedSurface>
              </View>

              <View style={styles.heroWrap}>
                <Text style={styles.heroTitle}>
                  Bắt đầu cùng{"\n"}
                  <Text style={styles.heroTitleBold}>trợ lý du lịch AI</Text>
                </Text>
              </View>

              <FrostedSurface intensity="card" style={styles.glassCard}>
                <Text accessibilityRole="header" style={styles.cardTitle}>
                  Tạo tài khoản
                </Text>

                <View style={styles.inputs}>
                  <TextField
                    autoCapitalize="words"
                    hideLabel
                    label="Họ và tên"
                    leadingIcon={
                      <UserRound
                        color={displayName ? tokens.color.ink : tokens.color.faint}
                        size={18}
                        strokeWidth={1.9}
                      />
                    }
                    onChangeText={onDisplayNameChange}
                    placeholder="Nhập họ và tên"
                    surface="glass"
                    testID="display-name-input"
                    value={displayName}
                  />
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
                    autoComplete="new-password"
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
                  <TextField
                    autoCapitalize="none"
                    autoComplete="new-password"
                    error={confirmPasswordError}
                    hideLabel
                    label="Xác nhận mật khẩu"
                    leadingIcon={
                      <LockKeyhole
                        color={confirmPassword ? tokens.color.ink : tokens.color.faint}
                        size={18}
                        strokeWidth={1.9}
                      />
                    }
                    onChangeText={onConfirmPasswordChange}
                    placeholder="Nhập lại mật khẩu"
                    secureTextEntry
                    surface="glass"
                    testID="confirm-password-input"
                    value={confirmPassword}
                  />
                </View>

                <Pressable
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: acceptedTerms }}
                  onPress={onToggleTerms}
                  style={styles.termsRow}
                  testID="terms-checkbox"
                >
                  <View style={[styles.checkbox, acceptedTerms && styles.checkboxChecked]}>
                    {acceptedTerms ? (
                      <Check color={tokens.color.ink} size={14} strokeWidth={2.6} />
                    ) : null}
                  </View>
                  <Text style={styles.termsText}>
                    Tôi đồng ý với <Text style={styles.termsBold}>Điều khoản</Text> và{" "}
                    <Text style={styles.termsBold}>Chính sách riêng tư</Text>
                  </Text>
                </Pressable>

                {errorMessage ? (
                  <View accessibilityRole="alert" style={styles.errorBanner}>
                    <Text style={styles.errorBannerText}>{errorMessage}</Text>
                  </View>
                ) : null}

                {!acceptedTerms ? (
                  <Text style={styles.termsHint}>Bạn cần đồng ý điều khoản để tạo tài khoản.</Text>
                ) : null}

                <AppButton
                  disabled={!acceptedTerms}
                  label="Đăng ký"
                  loading={submitting}
                  onPress={onSubmit}
                  variant="lime"
                />

                <Pressable accessibilityRole="button" hitSlop={8} onPress={onSwitchMode} style={styles.switchWrap}>
                  <Text style={styles.switchPrompt}>
                    Đã có tài khoản? <Text style={styles.switchAction}>Đăng nhập</Text>
                  </Text>
                </Pressable>
              </FrostedSurface>
            </View>
          </ScrollView>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </View>
  );
}
