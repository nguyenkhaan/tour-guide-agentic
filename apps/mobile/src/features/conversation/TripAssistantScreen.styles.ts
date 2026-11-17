import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: { flex: 1, gap: tokens.spacing.sm, paddingHorizontal: tokens.spacing.md },
  header: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: tokens.size.touchTarget },
  back: { alignItems: "center", borderRadius: tokens.radius.pill, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  headerCopy: { flex: 1, gap: tokens.spacing.xxs },
  title: { color: tokens.color.text, fontSize: 19, fontWeight: "800" },
  context: { color: tokens.color.primary, fontSize: 12, fontWeight: "700" },
  newSession: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 40, paddingHorizontal: tokens.spacing.sm },
  newSessionText: { color: tokens.color.primary, fontSize: 12, fontWeight: "800" },
  scroll: { flex: 1 },
  messages: { flexGrow: 1, gap: tokens.spacing.sm, paddingBottom: tokens.spacing.md, paddingTop: tokens.spacing.sm },
  empty: { alignItems: "center", gap: tokens.spacing.sm, justifyContent: "center", minHeight: 180, padding: tokens.spacing.lg },
  emptyTitle: { color: tokens.color.text, fontSize: 17, fontWeight: "800" },
  emptyText: { color: tokens.color.muted, fontSize: 14, lineHeight: 20, textAlign: "center" },
  bubble: { borderRadius: tokens.radius.lg, gap: tokens.spacing.xs, maxWidth: "88%", padding: tokens.spacing.md },
  userBubble: { alignSelf: "flex-end", backgroundColor: tokens.color.primary, borderBottomRightRadius: tokens.spacing.xs },
  assistantBubble: { alignSelf: "flex-start", backgroundColor: tokens.color.surfaceCool, borderBottomLeftRadius: tokens.spacing.xs },
  userText: { color: tokens.color.white, fontSize: 15, lineHeight: 22 },
  assistantText: { color: tokens.color.text, fontSize: 15, lineHeight: 22 },
  timestamp: { color: tokens.color.muted, fontSize: 10 },
  timestampLight: { color: tokens.color.infoSurfaceBright, fontSize: 10 },
  citation: { color: tokens.color.primary, fontSize: 11, lineHeight: 16 },
  progress: { color: tokens.color.muted, fontSize: 12, fontStyle: "italic", paddingHorizontal: tokens.spacing.sm },
  composer: { borderColor: tokens.color.borderLight, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.sm, padding: tokens.spacing.sm },
  input: { color: tokens.color.text, fontSize: 15, lineHeight: 21, maxHeight: 92, minHeight: 44, paddingHorizontal: tokens.spacing.sm, paddingTop: tokens.spacing.sm },
  sendRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  send: { flex: 1 },
  error: { color: tokens.color.danger, fontSize: 13, lineHeight: 18 },
  unavailable: { color: tokens.color.warningText, fontSize: 13, lineHeight: 19 }
});
