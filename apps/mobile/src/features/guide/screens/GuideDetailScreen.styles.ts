import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches GD-02 in docs/design/ui-redesign/06-guide.html.
export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl },
  // The photo runs under the status bar (`.phone.dark-status`).
  flush: { paddingTop: 0 },
  notice: { marginTop: 2 },
  pressed: { opacity: 0.9 },
  skeletonBadges: { flexDirection: "row", gap: 8 },
  rowCopy: { flex: 1, minWidth: 0 },
  // `.narr-card`: ink card, blue itile
  narrCard: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 14, marginTop: 8, padding: 16 },
  narrIcon: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: tokens.radius.sm, height: 44, justifyContent: "center", width: 44 },
  narrTitle: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 22 },
  narrCaption: { color: "rgba(255, 255, 255, 0.78)", fontFamily: tokens.font.regular, fontSize: 13, marginTop: 2 },
  // `.list-row` with lagoon itile
  askRow: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 14, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  askIcon: { alignItems: "center", backgroundColor: tokens.color.lagoonWash, borderRadius: tokens.radius.sm, height: 44, justifyContent: "center", width: 44 },
  askTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 22 },
  askCaption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 16 },
  // "Nguồn tham khảo" + `.src` rows
  sourcesTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26, marginTop: 12 },
  sources: { gap: 8 },
  source: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.md, flexDirection: "row", gap: 10, minHeight: 48, paddingHorizontal: 12, paddingVertical: 10 },
  sourceIndex: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: 8, height: 22, justifyContent: "center", width: 22 },
  sourceIndexText: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 11 },
  sourceCopy: { flex: 1, minWidth: 0 },
  sourceHost: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 12.5, lineHeight: 17 },
  sourceLicense: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 11.5, lineHeight: 16 }
});
