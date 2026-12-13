import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { StatusBar } from "expo-status-bar";
import { useState } from "react";
import {
  Image,
  KeyboardAvoidingView,
  Modal,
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

type LegalDocKind = "terms" | "privacy";

const LEGAL_DOCS: Record<LegalDocKind, { title: string; paragraphs: readonly string[] }> = {
  terms: {
    title: "Điều khoản sử dụng",
    paragraphs: [
      "TGA Lang Thang là ứng dụng trợ lý du lịch hỗ trợ lập lịch trình, thuyết minh có nguồn và xử lý sự cố cho các điểm đến được hỗ trợ (hiện có Đà Lạt và Nha Trang).",
      "Mọi thông tin giá vé, giờ mở cửa, thời tiết và lộ trình chưa có nguồn xác minh đều được gắn nhãn chưa xác minh; người dùng cần tự đối chiếu trước khi khởi hành.",
      "Tính năng đặt chỗ trong ứng dụng chỉ mang tính giả lập, không thực hiện thanh toán thật hay kết nối hệ thống đặt phòng thương mại."
    ]
  },
  privacy: {
    title: "Chính sách quyền riêng tư",
    paragraphs: [
      "Tài khoản được xác thực bằng JWT do máy chủ ứng dụng quản lý; dữ liệu chuyến đi và sở thích được cô lập riêng theo từng người dùng.",
      "Quyền vị trí chỉ được sử dụng trong phiên khi bạn cho phép và không bao giờ lưu tọa độ chính xác vào bộ nhớ dài hạn hoặc nhật ký vết (trace).",
      "Thời hạn lưu giữ dữ liệu: trạng thái chuyến đi 30 ngày, sở thích thường 90 ngày, thông tin sức khỏe nhạy cảm 30 ngày (chỉ lưu khi có đồng thuận riêng) và nhật ký trace 14 ngày. Bạn có thể xem, sửa hoặc xóa bộ nhớ sở thích bất kỳ lúc nào trong mục Hồ sơ."
    ]
  }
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
  const [legalDoc, setLegalDoc] = useState<LegalDocKind | null>(null);
  const activeDoc = legalDoc ? LEGAL_DOCS[legalDoc] : null;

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

            <View style={styles.termsRow}>
              <Pressable
                accessibilityLabel="Đồng ý điều khoản và chính sách riêng tư"
                accessibilityRole="checkbox"
                accessibilityState={{ checked: acceptedTerms }}
                hitSlop={6}
                onPress={onToggleTerms}
                testID="terms-checkbox"
              >
                <View style={[styles.checkbox, acceptedTerms && styles.checkboxChecked]}>
                  {acceptedTerms ? (
                    <MaterialIcons color={tokens.color.white} name="check" size={14} />
                  ) : null}
                </View>
              </Pressable>
              <Text style={styles.termsText}>
                <Text onPress={onToggleTerms}>Tôi đồng ý với </Text>
                <Text
                  accessibilityRole="link"
                  onPress={() => setLegalDoc("terms")}
                  style={styles.termsLink}
                  testID="terms-link"
                >
                  Điều khoản
                </Text>
                <Text onPress={onToggleTerms}> và </Text>
                <Text
                  accessibilityRole="link"
                  onPress={() => setLegalDoc("privacy")}
                  style={styles.termsLink}
                  testID="privacy-link"
                >
                  Chính sách riêng tư
                </Text>
              </Text>
            </View>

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

      <Modal
        animationType="fade"
        onRequestClose={() => setLegalDoc(null)}
        transparent
        visible={activeDoc !== null}
      >
        <View style={styles.legalBackdrop}>
          <View style={styles.legalCard} testID="legal-modal">
            <View style={styles.legalHeader}>
              <Text accessibilityRole="header" style={styles.legalTitle}>
                {activeDoc?.title}
              </Text>
              <Pressable
                accessibilityLabel="Đóng"
                accessibilityRole="button"
                hitSlop={8}
                onPress={() => setLegalDoc(null)}
                testID="legal-modal-close"
              >
                <MaterialIcons color={tokens.color.slateMuted} name="close" size={22} />
              </Pressable>
            </View>
            <ScrollView style={styles.legalScroll} showsVerticalScrollIndicator={false}>
              {activeDoc?.paragraphs.map((paragraph, index) => (
                <Text key={index} style={styles.legalBody}>
                  {paragraph}
                </Text>
              ))}
            </ScrollView>
            <AppButton
              label="Đã hiểu"
              onPress={() => setLegalDoc(null)}
              variant="primary"
            />
          </View>
        </View>
      </Modal>
    </View>
  );
}
