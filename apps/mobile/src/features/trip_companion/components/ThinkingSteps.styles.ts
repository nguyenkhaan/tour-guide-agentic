import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// 3 lines × 16px + 2 gaps × 4px: the block never pushes the transcript around.
export const THINKING_MAX_HEIGHT = 56;

export const styles = StyleSheet.create({
  block: { alignSelf: "flex-start", backgroundColor: tokens.color.card, borderBottomLeftRadius: 8, borderRadius: 22, maxWidth: "84%", paddingHorizontal: 15, paddingVertical: 12, ...tokens.shadow.card },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  badge: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 5, maxWidth: "100%", paddingHorizontal: 10, paddingVertical: 5 },
  badgeDone: { backgroundColor: tokens.color.greenSoft },
  badgeCurrent: { backgroundColor: tokens.color.limeSoft },
  badgeText: { flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  badgeDoneText: { color: tokens.color.greenDark, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  badgeCurrentText: { color: tokens.color.limeInk },
  expanded: { gap: 4 },
  row: { flexDirection: "row", alignItems: "center", gap: 6, minWidth: 0 },
  // WCAG AA for 12px text on white: muted is 4.9:1, mutedDark 7.5:1. Older steps are told
  // apart by colour, never by fading opacity, which would drop them below 4.5:1.
  text: { flexShrink: 1, fontSize: 12, lineHeight: 16, color: tokens.color.muted },
  currentText: { color: tokens.color.mutedDark },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: tokens.color.limeInk },
  iconSlot: { width: 10, alignItems: "center" },
  summary: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 32, alignSelf: "flex-start" }
});
