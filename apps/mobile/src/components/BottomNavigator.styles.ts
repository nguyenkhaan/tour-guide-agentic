import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  active: { color: tokens.color.primary, fontWeight: "700" },
  container: { backgroundColor: "rgba(250,251,255,0.92)", borderColor: "rgba(255,255,255,0.98)", borderWidth: 1.5, borderRadius: tokens.radius.pill, flexDirection: "row", minHeight: tokens.size.footer, marginHorizontal: tokens.spacing.sm, marginVertical: tokens.spacing.sm, padding: tokens.spacing.xs, shadowColor: tokens.color.text, shadowOpacity: 0.16, shadowRadius: 18, shadowOffset: { width: 0, height: 5 }, elevation: 7 },
  nativeContainer: { backgroundColor: "transparent", borderColor: "transparent" },
  glass: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, borderRadius: tokens.radius.pill },
  iconWrap: { alignItems: "center", borderRadius: tokens.radius.pill, height: 34, justifyContent: "center", width: 48, maxWidth: "100%" },
  iconWrapActive: { backgroundColor: "rgba(68,88,197,0.10)" },
  tabActive: { backgroundColor: "rgba(68,88,197,0.055)", borderColor: "rgba(68,88,197,0.12)" },
  tabPressed: { opacity: 0.72, transform: [{ scale: 0.96 }] },
  label: { color: tokens.color.muted, fontSize: 11, fontWeight: "600" },
  tab: { alignItems: "center", borderColor: "transparent", borderRadius: tokens.radius.pill, borderWidth: 1, flex: 1, gap: 2, justifyContent: "center", minHeight: tokens.size.touchTarget, minWidth: 0 }
});
