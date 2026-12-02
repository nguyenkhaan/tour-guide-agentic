import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  group: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 2, paddingLeft: tokens.spacing.sm, paddingRight: 4, paddingVertical: 4 },
  segment: { alignItems: "center", borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 34, minWidth: 38, paddingHorizontal: tokens.spacing.sm },
  segmentActive: { backgroundColor: tokens.color.ink },
  label: { color: tokens.color.textSecondary, fontFamily: tokens.font.bold, fontSize: 12, fontWeight: "800" },
  labelActive: { color: tokens.color.white }
});
