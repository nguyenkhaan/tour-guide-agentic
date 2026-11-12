import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  indicator: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.pill, height: "100%" },
  label: { color: tokens.color.muted, fontSize: 14, marginBottom: tokens.spacing.sm },
  track: { backgroundColor: tokens.color.border, borderRadius: tokens.radius.pill, height: 10, overflow: "hidden" },
  wrapper: { width: "100%" }
});
