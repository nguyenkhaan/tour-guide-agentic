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

import tuyenLamRegister from "../../../../assets/auth/tuyen-lam-register.jpg";
import { AppButton } from "../../../components/AppButton";
import { TextField } from "../../../components/FormControls";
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
  onBack?: () => void;
  onDisplayNameChange: (value: string) => void;
  onEmailChange: (value: string) => void;
  onPasswordChange: (value: string) => void;
  onConfirmPasswordChange: (value: string) => void;
  onToggleTerms: () => void;
  onSubmit: () => void;
  onSwitchMode: () => void;
};

/** Registration screen matching AUTH-02 in docs/design/ui-redesign/01-auth.html. */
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
  onBack,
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
          <View style={styles.hero}>
            <Image
              accessible={false}
              resizeMode="cover"
              source={tuyenLamRegister}
              style={styles.heroImage}
            />
            <View pointerEvents="none" style={styles.heroScrim} />
            <SafeAreaView edges={["top"]} style={styles.heroSafe}>
              <Pressable
                accessibilityLabel="Quay lại đăng nhập"
                accessibilityRole="button"
                hitSlop={4}
                onPress={onBack ?? onSwitchMode}
                style={styles.backHit}
                testID="register-back-btn"
              >
                <View style={styles.backCircle}>
                  <MaterialIcons color={tokens.color.white} name="arrow-back-ios-new" size={18} />
                </View>
              </Pressable>
            </SafeAreaView>
          </View>

          <SafeAreaView edges={["bottom"]} style={styles.sheet}>
            <View style={styles.sheetHeader}>
              <Text accessibilityRole="header" style={styles.sheetTitle}>
                Tạo tài khoản
              </Text>
              <Text style={styles.sheetSubtitle}>
                Lưu chuyến đi và sở thích của bạn.
              </Text>
            </View>

            {errorMessage ? (
              <View accessibilityRole="alert" style={styles.errorBanner}>
                <MaterialIcons color={tokens.color.alertRed} name="error" size={20} />
                <Text style={styles.errorBannerText}>{errorMessage}</Text>
              </View>
            ) : null}

            <View style={styles.inputs}>
              <TextField
                autoCapitalize="words"
                label="Họ và tên"
                leadingIcon={
                  <MaterialIcons
                    color={displayName ? tokens.color.ink : tokens.color.slateMuted}
                    name="person"
                    size={20}
                  />
                }
                onChangeText={onDisplayNameChange}
                placeholder="Nhập họ và tên"
                testID="display-name-input"
                value={displayName}
              />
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
                autoComplete="new-password"
                error={passwordError}
                hint="Ít nhất 8 ký tự"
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
              <TextField
                autoCapitalize="none"
                autoComplete="new-password"
                error={confirmPasswordError}
                label="Xác nhận mật khẩu"
                leadingIcon={
                  <MaterialIcons
                    color={confirmPassword ? tokens.color.ink : tokens.color.slateMuted}
                    name="lock"
                    size={20}
                  />
                }
                onChangeText={onConfirmPasswordChange}
                placeholder="Nhập lại mật khẩu"
                secureTextEntry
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
                  <MaterialIcons color={tokens.color.white} name="check" size={14} />
                ) : null}
              </View>
              <Text style={styles.termsText}>
                Tôi đồng ý với <Text style={styles.termsLink}>Điều khoản</Text> và{" "}
                <Text style={styles.termsLink}>Chính sách riêng tư</Text>
              </Text>
            </Pressable>

            {!acceptedTerms ? (
              <Text style={styles.termsHint}>Bạn cần đồng ý điều khoản để tạo tài khoản.</Text>
            ) : null}

            <AppButton
              disabled={!acceptedTerms}
              label="Đăng ký"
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
                Đã có tài khoản? <Text style={styles.switchAction}>Đăng nhập</Text>
              </Text>
            </Pressable>
          </SafeAreaView>
        </ScrollView>
      </KeyboardAvoidingView>
    </View>
  );
}
