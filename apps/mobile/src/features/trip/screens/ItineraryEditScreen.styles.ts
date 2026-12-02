import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/15-chinh-sua-diem-dung.html (stop editor) and keeps the replan form in the same language.
export const styles = StyleSheet.create({
  block: { gap: 10, marginBottom: 20 },
  chipsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 10 },
  sectionGap: { marginTop: 24 },
  // `.li` stop picker rows
  slotPickerList: { gap: 10 },
  slotPickerItem: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: "transparent", borderRadius: tokens.radius.listItem, borderWidth: 1.5, flexDirection: "row", gap: 14, paddingHorizontal: 16, paddingVertical: 12, ...tokens.shadow.card },
  slotPickerItemSelected: { borderColor: tokens.color.ink },
  slotPickerCopy: { flex: 1, minWidth: 0 },
  slotPickerTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  slotPickerMeta: { fontSize: 9.5, marginTop: 2 },
  // 01 · Địa điểm (`.li` with a 56px photo)
  stopInfoCard: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, flexDirection: "row", gap: 14, marginTop: 10, paddingBottom: 10, paddingLeft: 10, paddingRight: 14, paddingTop: 10, ...tokens.shadow.card },
  stopThumb: { borderRadius: 16, height: 56, width: 56 },
  stopIconFallback: { alignItems: "center", backgroundColor: tokens.color.greenSoft, borderRadius: 16, height: 56, justifyContent: "center", width: 56 },
  stopInfoBody: { flex: 1, minWidth: 0 },
  stopInfoName: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  stopInfoChangeHint: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, marginTop: 2 },
  // 02 · Khung giờ: two cards with large mono times
  timeRow: { flexDirection: "row", gap: 10, marginTop: 10 },
  timeCard: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flex: 1, padding: 14, ...tokens.shadow.card },
  timeInput: { color: tokens.color.ink, fontFamily: tokens.font.monoSemibold, fontSize: 20, marginTop: 4, padding: 0 },
  // 03 · Ghi chú (`.input.area`)
  noteInput: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.input, color: tokens.color.ink, fontFamily: tokens.font.regular, fontSize: 15, marginTop: 10, minHeight: 96, paddingHorizontal: 18, paddingTop: 16, textAlignVertical: "top" },
  counter: { marginTop: 6, textAlign: "right" },
  quickLabel: { marginTop: 18 },
  // `.alert.r`
  findingsCard: { backgroundColor: tokens.color.redSoft, borderRadius: tokens.radius.alert, flexDirection: "row", gap: 12, marginTop: 18, paddingHorizontal: 16, paddingVertical: 14 },
  findingsCopy: { flex: 1 },
  findingsTitle: { color: tokens.color.redDark, fontFamily: tokens.font.bold, fontSize: 14, marginBottom: 2 },
  finding: { color: tokens.color.redDark, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  actionRow: { flexDirection: "row", gap: 10, marginTop: 20 },
  cancelButton: { flex: 1 },
  saveButton: { flex: 1.6 },
  removeButton: { alignItems: "center", alignSelf: "center", flexDirection: "row", gap: 6, marginTop: 14, minHeight: 44, paddingHorizontal: 16 },
  removeButtonText: { color: tokens.color.red, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  disabledNotice: { backgroundColor: tokens.color.claySoft, borderRadius: tokens.radius.alert, marginBottom: 16, paddingHorizontal: 16, paddingVertical: 14 },
  disabledNoticeText: { color: tokens.color.clayDark, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14 },
  errorText: { color: tokens.color.red, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 18, marginTop: 14 },
  // Replan form: mono-labelled sections on white cards
  aiOptimizeBanner: { backgroundColor: tokens.color.limeSoft, borderRadius: tokens.radius.alert, flexDirection: "row", gap: 12, marginBottom: 16, paddingHorizontal: 16, paddingVertical: 14 },
  aiOptimizeBannerTextCol: { flex: 1, gap: 2 },
  aiOptimizeTitle: { color: tokens.color.limeInk, fontFamily: tokens.font.bold, fontSize: 14 },
  aiOptimizeDesc: { color: tokens.color.limeInk, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  sectionCard: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, gap: 10, marginBottom: 12, padding: 16, ...tokens.shadow.card },
  sectionLabel: { color: tokens.color.muted, fontFamily: tokens.font.monoSemibold, fontSize: tokens.type.mono, letterSpacing: 1.1, textTransform: "uppercase" },
  preferenceHelper: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 17.5 },
  modeRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 }
});
