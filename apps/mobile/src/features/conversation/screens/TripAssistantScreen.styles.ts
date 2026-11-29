import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { flex: 1 },
  newSession: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, justifyContent: "center", minHeight: tokens.size.touchTarget, paddingHorizontal: 12 },
  newSessionText: { color: tokens.color.primary, fontSize: tokens.type.meta, fontWeight: "700" },
  banner: { paddingHorizontal: tokens.spacing.md, paddingBottom: tokens.spacing.xs },
  scroll: { flex: 1 },
  messages: { flexGrow: 1, gap: 12, paddingBottom: tokens.spacing.md, paddingHorizontal: tokens.spacing.md, paddingTop: tokens.spacing.sm }
});
