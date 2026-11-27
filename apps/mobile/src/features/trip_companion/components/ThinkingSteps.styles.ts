import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// 3 lines × 16px + 2 gaps × 4px: the block never pushes the transcript around.
export const THINKING_MAX_HEIGHT = 56;

export const styles = StyleSheet.create({
  block: { gap: 4, maxHeight: THINKING_MAX_HEIGHT, overflow: "hidden" },
  expanded: { gap: 4 },
  row: { flexDirection: "row", alignItems: "center", gap: 6, minWidth: 0 },
  // WCAG AA for 12px text on white: muted is 4.9:1, mutedDark 7.5:1. Older steps are told
  // apart by colour, never by fading opacity, which would drop them below 4.5:1.
  text: { flexShrink: 1, fontSize: 12, lineHeight: 16, color: tokens.color.muted },
  currentText: { color: tokens.color.mutedDark },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: tokens.color.mutedDark },
  iconSlot: { width: 10, alignItems: "center" },
  summary: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 32, alignSelf: "flex-start" }
});
