import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// PRO-03 in docs/design/ui-redesign/08-profile.html: bottom sheet with `.mem` summary.
export const styles = StyleSheet.create({
  backdrop: { backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "flex-end" },
  card: { backgroundColor: tokens.color.card, borderTopLeftRadius: 32, borderTopRightRadius: 32, maxHeight: "90%", paddingBottom: 32, paddingHorizontal: 24, paddingTop: 12, width: "100%", ...tokens.shadow.nav },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 2, height: 4, marginBottom: 18, width: 40 },
  header: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 16 },
  headerCopy: { flex: 1, minWidth: 0 },
  icon: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.sm, height: 44, justifyContent: "center", width: 44 },
  title: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12.5, lineHeight: 17 },
  content: { gap: 14 },
  // `.mem` / `.mem.sens`
  mem: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.xl, paddingHorizontal: 16, paddingVertical: 14 },
  memSensitive: { backgroundColor: tokens.color.alertWash },
  memOverline: { alignItems: "center", flexDirection: "row", gap: 4 },
  overline: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16, textTransform: "uppercase" },
  overlineSensitive: { color: tokens.color.alertRed },
  memTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 22, marginBottom: 6, marginTop: 4 },
  preview: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.xl, gap: 4, paddingHorizontal: 16, paddingVertical: 12 },
  kv: { borderTopColor: "rgba(15,23,42,0.06)", borderTopWidth: 1, flexDirection: "row", gap: 12, justifyContent: "space-between", paddingVertical: 8 },
  kvLast: {},
  kvKey: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13 },
  kvValue: { color: tokens.color.inkSoft, flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 13, textAlign: "right" },
  summary: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14 },
  text: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 21 },
  quote: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 13.5, lineHeight: 21 },
  error: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  // Replacement choice (`.opt` radio row)
  conflict: { backgroundColor: tokens.color.skyGround, borderColor: "transparent", borderRadius: tokens.radius.md, borderWidth: 1.5, gap: 4, minHeight: 56, padding: 12 },
  selected: { backgroundColor: tokens.color.lagoonWash, borderColor: tokens.color.lagoon },
  actions: { gap: 8, marginTop: 6 },
  action: {}
});
