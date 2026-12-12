import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

// PRO-01 in docs/design/ui-redesign/08-profile.html.
const idCardGradient = {
  experimental_backgroundImage: "linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  dimmed: { opacity: 0.5 },
  headerHit: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  // `.icon-btn`
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.mist, borderRadius: 20, borderWidth: 1, height: 40, justifyContent: "center", width: 40, ...tokens.shadow.hairline },
  // `.icon-btn.glass`
  glassButton: { alignItems: "center", backgroundColor: "rgba(255,255,255,0.18)", borderColor: "rgba(255,255,255,0.28)", borderRadius: 20, borderWidth: 1, height: 40, justifyContent: "center", width: 40 },
  // `.id-card`
  profileCard: { backgroundColor: tokens.color.roamBlue, borderRadius: tokens.radius.sheet, overflow: "hidden", padding: 22, ...idCardGradient, ...tokens.shadow.cta },
  deco: { position: "absolute", right: -30, top: -30 },
  identityRow: { alignItems: "center", flexDirection: "row", gap: 12 },
  identityCopy: { flex: 1, minWidth: 0 },
  avatar: { alignItems: "center", backgroundColor: tokens.color.white, borderColor: "rgba(255,255,255,0.4)", borderRadius: 32, borderWidth: 3, height: 64, justifyContent: "center", width: 64 },
  initial: { color: tokens.color.roamBlue, fontFamily: tokens.font.extrabold, fontSize: 26 },
  name: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 28 },
  email: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: 13.5 },
  stats: { flexDirection: "row", gap: 8, marginTop: 18 },
  stat: { backgroundColor: "rgba(15,23,42,0.18)", borderRadius: tokens.radius.lg, flex: 1, paddingHorizontal: 12, paddingVertical: 10 },
  statValue: { color: tokens.color.white, fontFamily: tokens.font.extrabold, fontSize: 22, lineHeight: 28 },
  statSkeleton: { backgroundColor: "rgba(255,255,255,0.35)", borderRadius: 6, height: 22, marginVertical: 3, width: 28 },
  statLabel: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: 12 },
  // `.t-over.grp-title`
  groupTitle: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16, marginBottom: 10, marginTop: 24 },
  // `.seg.sm` inline VI/EN
  seg: { backgroundColor: "rgba(226,232,240,0.6)", borderRadius: tokens.radius.md, flexDirection: "row", gap: 4, padding: 4, width: 120 },
  segItem: { alignItems: "center", borderRadius: 12, flex: 1, height: 34, justifyContent: "center" },
  segItemOn: { backgroundColor: tokens.color.roamBlue, ...tokens.shadow.hairline },
  segText: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  segTextOn: { color: tokens.color.white, fontFamily: tokens.font.bold },
  inlineError: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20, marginTop: 8 },
  logout: { marginTop: 20 },
  modalAvatar: { backgroundColor: tokens.color.roamBlueWash, borderColor: tokens.color.card },
  editorError: { alignSelf: "stretch", color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 20 },
  fullWidth: { alignSelf: "stretch" },
  modalBackdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  modalScroll: { maxHeight: "92%", maxWidth: 480, width: "100%" },
  modalCard: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.sheet, gap: tokens.spacing.md, padding: tokens.spacing.lg, ...tokens.shadow.floating },
  modalHeader: { alignItems: "center", alignSelf: "stretch", flexDirection: "row", justifyContent: "space-between" },
  modalTitle: { color: tokens.color.text, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: tokens.type.heading, fontWeight: "700" },
  closeButton: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.pill, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  localeField: { alignSelf: "stretch", gap: tokens.spacing.sm },
  localeOptions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  fieldLabelRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, marginBottom: tokens.spacing.xs },
  fieldLabel: { color: tokens.color.text, fontFamily: tokens.font.semibold, fontSize: 15, fontWeight: "600" },
  modalActions: { alignSelf: "stretch", flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  modalAction: { flexBasis: 120, flexGrow: 1 }
});

export const preferenceStyles = StyleSheet.create({
  group: { backgroundColor: tokens.color.surfaceSoft, borderRadius: tokens.radius.md, gap: tokens.spacing.sm, marginBottom: tokens.spacing.sm, padding: tokens.spacing.sm + tokens.spacing.xs },
  groupHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  key: { color: tokens.color.text, flexShrink: 1, fontSize: 14, fontWeight: "800" },
  iconButton: { alignItems: "center", height: 32, justifyContent: "center", width: 32 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.xs + 2 },
  badge: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, maxWidth: "100%", minHeight: 32, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs },
  badgeText: { color: tokens.color.primary, flexShrink: 1, fontSize: 13, fontWeight: "600" },
  addValue: { alignItems: "center", borderColor: tokens.color.primary, borderRadius: tokens.radius.pill, borderStyle: "dashed", borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, minHeight: 32, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs },
  addValueText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" },
  addGroup: { alignItems: "center", borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderStyle: "dashed", borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, justifyContent: "center", minHeight: tokens.size.touchTarget },
  groupInput: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs },
  inlineInput: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, minHeight: 32, minWidth: 100, paddingHorizontal: tokens.spacing.sm, paddingVertical: 4 }
});
