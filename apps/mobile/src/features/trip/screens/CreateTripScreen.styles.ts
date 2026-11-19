import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  actionArea: { gap: tokens.spacing.xs, marginTop: "auto", paddingTop: tokens.spacing.lg },
  autosave: { color: tokens.color.success, fontSize: 13, lineHeight: 18 },
  autosaveDetail: { color: tokens.color.muted, fontSize: 13, marginBottom: tokens.spacing.lg },
  compass: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, height: 48, justifyContent: "center", marginBottom: tokens.spacing.lg, width: 48 },
  content: { flex: 1 },
  destinationList: { flex: 1, gap: tokens.spacing.md, marginTop: tokens.spacing.md },
  header: { alignItems: "center", flexDirection: "row", marginHorizontal: -tokens.spacing.sm, marginTop: -tokens.spacing.sm },
  headerSpacer: { width: tokens.size.touchTarget },
  navTitle: { color: tokens.color.text, flex: 1, fontSize: 20, fontWeight: "600", textAlign: "center" },
  subtitle: { color: tokens.color.muted, fontSize: 16, lineHeight: 23, marginBottom: tokens.spacing.lg },
  title: { color: tokens.color.text, fontSize: 30, fontWeight: "800", lineHeight: 37, marginBottom: tokens.spacing.sm }
});
