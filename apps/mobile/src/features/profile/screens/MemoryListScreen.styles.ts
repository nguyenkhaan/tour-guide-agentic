import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: 12, marginTop: 16, paddingBottom: tokens.spacing.md },
  addHit: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  // `.icon-btn` filled blue
  addButton: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 20, height: 40, justifyContent: "center", width: 40 },
  addButtonDisabled: { opacity: 0.5 },
  // `.banner.info`
  alert: { alignItems: "flex-start", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.lg, flexDirection: "row", gap: 12, marginTop: 8, padding: 14 },
  alertText: { color: tokens.color.roamBlueDeep, flex: 1, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  chipScroll: { marginHorizontal: -24, marginTop: 16 },
  chipRow: { gap: 8, paddingHorizontal: 24 },
  // `.mem` / `.mem.sens`
  card: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  cardSensitive: { backgroundColor: tokens.color.alertWash, elevation: 0, shadowOpacity: 0 },
  cardHead: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  overlineRow: { alignItems: "center", flexDirection: "row", gap: 4 },
  overline: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16, textTransform: "uppercase" },
  overlineSensitive: { color: tokens.color.alertRed },
  cardTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 16, lineHeight: 24, marginTop: 4 },
  cardMeta: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 16, marginTop: 4 },
  cardMetaSensitive: { color: tokens.color.alertRed },
  // CreateMemoryForm card
  createHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, marginBottom: 8 },
  createClose: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.pill, height: 44, justifyContent: "center", width: 44 },
  createClosePressed: { backgroundColor: tokens.color.mist },
  createCloseDisabled: { opacity: 0.45 },
  describe: { borderTopColor: tokens.color.mist, borderTopWidth: 1, gap: 8, marginTop: 12, paddingTop: 8 },
  describeToggle: { alignItems: "center", flexDirection: "row", gap: 8, minHeight: tokens.size.touchTarget },
  describeToggleText: { color: tokens.color.roamBlue, flex: 1, fontFamily: tokens.font.semibold, fontSize: 14 },
  createFooter: { borderTopColor: tokens.color.mist, borderTopWidth: 1, marginTop: 12, paddingTop: 16 },
  meta: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13 },
  detail: { borderTopColor: tokens.color.mist, borderTopWidth: 1, gap: 8, marginTop: 12, paddingTop: 12 },
  detailRow: { alignItems: "flex-start", flexDirection: "row", gap: 8 },
  detailLabel: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13, width: 88 },
  detailValue: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 19 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  // Form fields: light label + `.input` (14.5px regular) and `.chips` choices
  field: { gap: 8, marginTop: 14 },
  fieldLabel: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 13, lineHeight: 18 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  inputInvalid: { borderColor: tokens.color.alertRed },
  fieldError: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 12.5, lineHeight: 18 },
  hint: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: 12.5, lineHeight: 18, marginTop: 10 },
  createTitle: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.bold, fontSize: 16, lineHeight: 24 },
  input: { backgroundColor: tokens.color.skyGround, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 14.5, minHeight: 48, paddingHorizontal: 14, paddingVertical: 10 },
  errorText: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5 }
});
