import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  card: { borderColor: tokens.color.border, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.sm, padding: tokens.spacing.md },
  cardBody: { flex: 1, gap: tokens.spacing.xxs },
  cardEyebrow: { color: tokens.color.muted, fontSize: 12, fontWeight: "600" },
  cardPressed: { opacity: 0.82 },
  cardSelected: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primary, borderWidth: 2 },
  cardTopLine: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  destinationArt: { alignItems: "center", backgroundColor: tokens.color.destinationWarm, borderRadius: tokens.radius.sm, height: 88, justifyContent: "center", width: 88 },
  destinationArtBeach: { backgroundColor: tokens.color.destinationBeach },
  destinationArtText: { color: tokens.color.white, fontSize: 18, fontWeight: "800" },
  destinationDescription: { color: tokens.color.muted, fontSize: 13, lineHeight: 19 },
  destinationName: { color: tokens.color.text, fontSize: 17, fontWeight: "700" },
  rating: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xxs },
  ratingLabel: { color: tokens.color.warning, fontSize: 13, fontWeight: "700" },
  tag: { alignSelf: "flex-start", backgroundColor: tokens.color.white, borderRadius: tokens.radius.pill, color: tokens.color.primary, fontSize: 12, fontWeight: "600", marginTop: tokens.spacing.sm, overflow: "hidden", paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.xs }
});
