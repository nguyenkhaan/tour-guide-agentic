import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    gap: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.lg,
    backgroundColor: tokens.color.card
  },
  header: { gap: 6 },
  eyebrowRow: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", gap: 8 },
  typeLabel: { color: tokens.color.roamBlue, fontFamily: tokens.font.semibold, fontSize: 12, letterSpacing: 0.3, textTransform: "uppercase" },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, backgroundColor: tokens.color.mist },
  badgeText: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 11 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 16 },
  summary: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  approved: { color: tokens.color.lagoonInk, fontFamily: tokens.font.semibold, fontSize: 13, lineHeight: 20 },
  section: { gap: 6, paddingTop: 8, borderTopWidth: 1, borderTopColor: tokens.color.mist },
  sectionTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13 },
  day: { gap: 4 },
  dayTitle: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 12 },
  slot: { gap: 2, paddingLeft: 8 },
  slotName: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 13 },
  meta: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: 12 },
  cost: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 13 },
  warning: { color: tokens.color.cautionAmber, fontFamily: tokens.font.medium, fontSize: 12 },
  finding: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 12, lineHeight: 18 },
  diffRow: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 12, lineHeight: 18 },
  consentRow: { alignItems: "center", flexDirection: "row", gap: 10 },
  consentLabel: { flex: 1, color: tokens.color.slate, fontFamily: tokens.font.medium, fontSize: 13 },
  actions: { flexDirection: "row", gap: 8 },
  action: { flex: 1 },
  error: { padding: 10, borderRadius: tokens.radius.md, backgroundColor: tokens.color.alertWash },
  errorText: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 18 },
  staticStatus: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12 }
});
