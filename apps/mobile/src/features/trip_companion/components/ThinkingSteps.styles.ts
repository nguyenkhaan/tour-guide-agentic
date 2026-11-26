import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// 3 lines × 16px + 2 gaps × 4px: the block never pushes the transcript around.
export const THINKING_MAX_HEIGHT = 56;

export const styles = StyleSheet.create({
  block: { gap: 4, maxHeight: THINKING_MAX_HEIGHT, overflow: "hidden" },
  expanded: { gap: 4 },
  row: { flexDirection: "row", alignItems: "center", gap: 6, minWidth: 0 },
  text: { flexShrink: 1, fontSize: 12, lineHeight: 16, color: tokens.color.mutedStrong },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: tokens.color.mutedStrong },
  iconSlot: { width: 10, alignItems: "center" },
  summary: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 32, alignSelf: "flex-start" }
});
