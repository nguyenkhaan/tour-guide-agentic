import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    gap: 10,
    padding: 14,
    borderWidth: 1,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.lg,
    backgroundColor: tokens.color.card
  },
  header: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", gap: 8 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 15 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, backgroundColor: tokens.color.roamBlueWash },
  badgeText: { color: tokens.color.roamBlue, fontFamily: tokens.font.semibold, fontSize: 11 },
  chip: { gap: 3, padding: 10, borderWidth: 1, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.md, backgroundColor: tokens.color.mist },
  chipSelected: { borderColor: tokens.color.roamBlue, backgroundColor: tokens.color.roamBlueWash },
  chipTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13 },
  meta: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: 12 },
  error: { padding: 10, borderRadius: tokens.radius.md, backgroundColor: tokens.color.alertWash },
  errorText: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 12 }
});
