import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl, paddingHorizontal: tokens.spacing.md },
  header: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, paddingTop: tokens.spacing.sm },
  back: { alignItems: "center", borderRadius: tokens.radius.pill, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  headerTitle: { color: tokens.color.text, flex: 1, fontSize: 16, fontWeight: "800" },
  language: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 40, paddingHorizontal: tokens.spacing.sm },
  languageText: { color: tokens.color.primary, fontSize: 12, fontWeight: "800" },
  actionSection: { backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.lg, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  actionTitle: { color: tokens.color.text, fontSize: 17, fontWeight: "800" },
  actionHint: { color: tokens.color.muted, fontSize: 13, lineHeight: 19 },
  modeRow: { flexDirection: "row", gap: tokens.spacing.sm },
  mode: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderIndigo, borderRadius: tokens.radius.pill, borderWidth: 1, flex: 1, justifyContent: "center", minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.sm },
  modeActive: { backgroundColor: tokens.color.primary, borderColor: tokens.color.primary },
  modeText: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" },
  modeTextActive: { color: tokens.color.white },
  narration: { backgroundColor: tokens.color.surface, borderRadius: tokens.radius.md, gap: tokens.spacing.sm, padding: tokens.spacing.sm },
  narrationText: { color: tokens.color.text, fontSize: 15, lineHeight: 23 },
  progress: { color: tokens.color.muted, fontSize: 12 },
  citation: { color: tokens.color.primary, fontSize: 12, lineHeight: 18 },
  sourceSection: { gap: tokens.spacing.sm },
  source: { color: tokens.color.muted, fontSize: 12, lineHeight: 18 },
  unavailable: { color: tokens.color.warningText, fontSize: 13, lineHeight: 19 }
});
