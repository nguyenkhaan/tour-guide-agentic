import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  attribution: { backgroundColor: tokens.color.backdrop, borderRadius: tokens.radius.sm, bottom: tokens.spacing.sm, color: tokens.color.white, fontSize: 11, left: tokens.spacing.sm, maxWidth: "90%", overflow: "hidden", paddingHorizontal: tokens.spacing.sm, paddingVertical: 2, position: "absolute" },
  fallback: { alignItems: "center", backgroundColor: tokens.color.imageFallback, borderRadius: tokens.radius.md, gap: tokens.spacing.xs, justifyContent: "center", padding: tokens.spacing.sm, width: "100%" },
  fallbackText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700", textAlign: "center" },
  frame: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, overflow: "hidden", position: "relative", width: "100%" },
  fill: { borderRadius: 0, height: "100%" },
  image: { height: "100%", width: "100%" }
});
