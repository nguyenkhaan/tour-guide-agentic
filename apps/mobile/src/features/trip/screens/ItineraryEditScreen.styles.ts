import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  header: {
    alignItems: "center",
    flexDirection: "row",
    marginHorizontal: -tokens.spacing.sm,
    marginTop: -tokens.spacing.sm
  },
  headerSpacer: { width: tokens.size.touchTarget },
  assistantHeaderButton: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  navTitle: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 18,
    textAlign: "center"
  },
  content: { flex: 1, gap: 16 },
  contextPill: {
    alignSelf: "flex-start",
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.pill,
    marginTop: tokens.spacing.xs,
    paddingHorizontal: 12,
    paddingVertical: 5
  },
  contextPillText: {
    color: tokens.color.greenDark,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 11,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: 24,
    letterSpacing: -0.4
  },
  subtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: 14,
    lineHeight: 20
  },
  sectionCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 12,
    padding: 18,
    ...tokens.shadow.card
  },
  sectionHeaderRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  sectionHeaderLabel: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  stopInfoCard: {
    alignItems: "center",
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.listItem,
    flexDirection: "row",
    gap: 12,
    padding: 12
  },
  stopThumb: {
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.icon,
    height: 56,
    width: 56
  },
  stopIconFallback: {
    alignItems: "center",
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.icon,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  stopInfoBody: { flex: 1, gap: 2 },
  stopInfoName: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 16
  },
  stopInfoMeta: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoMedium,
    fontSize: 11.5
  },
  stopInfoChangeHint: {
    color: tokens.color.green,
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    marginTop: 2
  },
  timeRow: { flexDirection: "row", gap: 10 },
  timeCol: { flex: 1 },
  sectionLabel: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14 },
  preferenceSection: { gap: 10 },
  preferenceHelper: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19 },
  modeRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  action: { gap: 10, marginTop: tokens.spacing.xs },
  removeButton: {
    alignItems: "center",
    backgroundColor: tokens.color.redSoft,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    minHeight: 50,
    paddingHorizontal: 18
  },
  removeButtonText: {
    color: tokens.color.red,
    fontFamily: tokens.font.semibold,
    fontSize: 14
  },
  aiOptimizeBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.limeSoft,
    borderRadius: tokens.radius.alert,
    flexDirection: "row",
    gap: 10,
    marginTop: tokens.spacing.xs,
    padding: 16
  },
  aiOptimizeBannerTextCol: { flex: 1, gap: 4 },
  aiOptimizeTitle: { color: tokens.color.limeInk, fontFamily: tokens.font.bold, fontSize: 16 },
  aiOptimizeDesc: { color: tokens.color.limeInk, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19 },
  disabledNotice: { backgroundColor: tokens.color.claySoft, borderRadius: tokens.radius.alert, padding: 14 },
  disabledNoticeText: { color: tokens.color.clayDark, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  findingsCard: {
    backgroundColor: tokens.color.redSoft,
    borderRadius: tokens.radius.alert,
    gap: 6,
    padding: 16
  },
  findingsTitle: { color: tokens.color.redDark, fontFamily: tokens.font.bold, fontSize: 14.5 },
  finding: { color: tokens.color.redDark, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 20 },
  errorText: { color: tokens.color.red, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14.5, lineHeight: 21 },
  slotPickerList: { gap: 8 },
  slotPickerItem: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.listItem,
    borderWidth: 1.5,
    gap: 2,
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: 16,
    paddingVertical: 12
  },
  slotPickerItemSelected: {
    backgroundColor: tokens.color.ink,
    borderColor: tokens.color.ink
  },
  slotPickerTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14 },
  slotPickerMeta: { color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 11.5 }
});
