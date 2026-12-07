import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  indicator: { backgroundColor: tokens.color.ink, borderRadius: tokens.radius.pill, height: "100%" },
  label: { color: tokens.color.muted, fontFamily: tokens.font.medium, fontSize: tokens.type.supporting, marginBottom: tokens.spacing.sm },
  track: { backgroundColor: tokens.color.line, borderRadius: tokens.radius.pill, height: 6, overflow: "hidden" },
  wrapper: { width: "100%" }
});
