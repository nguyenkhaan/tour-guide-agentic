import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  attribution: { backgroundColor: "rgba(23,27,48,0.68)", bottom: tokens.spacing.xs, color: tokens.color.white, fontSize: 10, left: tokens.spacing.xs, maxWidth: "92%", paddingHorizontal: tokens.spacing.xs, position: "absolute" },
  fallback: { alignItems: "center", backgroundColor: tokens.color.imageFallback, borderRadius: tokens.radius.md, justifyContent: "center", padding: tokens.spacing.sm },
  fallbackText: { color: tokens.color.primary, fontSize: 15, fontWeight: "800", textAlign: "center" },
  frame: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, overflow: "hidden", position: "relative", width: "100%" },
  image: { height: "100%", width: "100%" },
  unavailable: { color: tokens.color.muted, fontSize: 11, marginTop: tokens.spacing.xs }
});
