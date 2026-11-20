import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  brandIcon: { alignItems: "center", backgroundColor: tokens.color.primaryGhost, borderRadius: tokens.radius.md, height: 42, justifyContent: "center", width: 42 },
  brandRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  brandSubtitle: { color: tokens.color.muted, fontSize: 14, marginTop: tokens.spacing.sm },
  brandText: { color: tokens.color.primary, fontSize: 26, fontWeight: "800" },
  checkbox: { alignItems: "center", borderColor: tokens.color.primary, borderRadius: 4, borderWidth: 1, height: 21, justifyContent: "center", marginTop: 1, width: 21 },
  checkboxChecked: { backgroundColor: tokens.color.primary },
  content: { gap: tokens.spacing.lg, paddingHorizontal: tokens.spacing.lg },
  divider: { backgroundColor: tokens.color.border, flex: 1, height: 1 },
  dividerRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  dividerText: { color: tokens.color.muted, fontSize: 13 },
  error: { color: tokens.color.danger, fontSize: 14, lineHeight: 20 },
  form: { gap: tokens.spacing.md },
  forgotButton: { alignSelf: "flex-end", marginTop: -tokens.spacing.xs },
  forgotText: { color: tokens.color.primary, fontSize: 14, fontWeight: "600" },
  heading: { gap: tokens.spacing.sm },
  heroArtwork: { borderRadius: tokens.radius.xl, height: 148, marginTop: tokens.spacing.lg, width: "100%" },
  loginHeader: { paddingTop: tokens.spacing.xxl },
  navSpacer: { width: 25 },
  registerIcon: { alignItems: "center", backgroundColor: tokens.color.primaryGhost, borderRadius: tokens.radius.lg, height: 50, justifyContent: "center", width: 50 },
  registerNav: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", paddingTop: tokens.spacing.xs },
  registerNavTitle: { color: tokens.color.text, fontSize: 22, fontWeight: "700" },
  socialButton: { alignItems: "center", backgroundColor: tokens.color.surfaceSoft, borderRadius: tokens.radius.md, flex: 1, height: 48, justifyContent: "center" },
  socialLogo: { height: 25, width: 25 },
  socialRow: { flexDirection: "row", gap: tokens.spacing.sm },
  socialSection: { gap: tokens.spacing.md, marginTop: tokens.spacing.xs },
  strengthFill: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.pill, height: "100%", width: "74%" },
  strengthText: { color: tokens.color.success, fontSize: 13, marginTop: -tokens.spacing.sm },
  strengthTrack: { backgroundColor: tokens.color.borderStrong, borderRadius: tokens.radius.pill, height: 10, overflow: "hidden" },
  subtitle: { color: tokens.color.muted, fontSize: 16, lineHeight: 23 },
  termsHint: { color: tokens.color.danger, fontSize: 13, marginTop: -tokens.spacing.xs },
  termsRow: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm },
  termsText: { color: tokens.color.muted, flex: 1, fontSize: 13, lineHeight: 20 },
  title: { color: tokens.color.text, fontSize: 27, fontWeight: "800" }
});
