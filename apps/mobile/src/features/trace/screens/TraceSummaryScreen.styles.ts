import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  chips: { gap: tokens.spacing.sm },
  chip: { backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 38, paddingHorizontal: tokens.spacing.md },
  chipActive: { backgroundColor: tokens.color.primary },
  chipText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" },
  chipTextActive: { color: tokens.color.white },
  timeline: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, padding: tokens.spacing.md },
  step: { flexDirection: "row", gap: tokens.spacing.sm },
  rail: { alignItems: "center", width: 34 },
  dot: { alignItems: "center", backgroundColor: tokens.color.white, borderRadius: tokens.radius.pill, borderWidth: 2, height: 34, justifyContent: "center", width: 34 },
  line: { backgroundColor: tokens.color.borderSubtle, flex: 1, minHeight: 16, width: 2 },
  stepCopy: { flex: 1, gap: 2, minWidth: 0, paddingBottom: tokens.spacing.md },
  stepTitle: { color: tokens.color.text, fontSize: 15, fontWeight: "800" },
  stepDetail: { color: tokens.color.textSecondary, fontSize: 13 },
  stepMeta: { alignItems: "center", flexDirection: "row", gap: 4, marginTop: 2 },
  stepState: { fontSize: 12, fontWeight: "700" },
  stepTime: { color: tokens.color.muted, fontSize: 12 }
});
