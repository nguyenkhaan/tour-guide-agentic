import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  chips: { gap: tokens.spacing.sm },
  chip: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.pill, borderWidth: 1, justifyContent: "center", minHeight: 40, paddingHorizontal: tokens.spacing.md },
  chipActive: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  chipText: { color: tokens.color.textSecondary, fontFamily: tokens.font.bold, fontSize: 13, fontWeight: "700" },
  chipTextActive: { color: tokens.color.white },
  timeline: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.xl, borderWidth: 1, padding: tokens.spacing.md, ...tokens.shadow.card },
  step: { flexDirection: "row", gap: tokens.spacing.sm },
  rail: { alignItems: "center", width: 34 },
  dot: { alignItems: "center", backgroundColor: tokens.color.white, borderRadius: tokens.radius.pill, borderWidth: 2, height: 34, justifyContent: "center", width: 34 },
  line: { backgroundColor: tokens.color.timelineDash, flex: 1, minHeight: 16, width: 2 },
  stepCopy: { flex: 1, gap: 2, minWidth: 0, paddingBottom: tokens.spacing.md },
  stepTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: 15, fontWeight: "800" },
  stepDetail: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: 13 },
  stepMeta: { alignItems: "center", flexDirection: "row", gap: 4, marginTop: 2 },
  stepState: { fontFamily: tokens.font.bold, fontSize: 12, fontWeight: "700" },
  stepTime: { color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 11 }
});
