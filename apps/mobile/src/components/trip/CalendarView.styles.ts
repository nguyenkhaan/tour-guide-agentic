import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  closeButton: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  day: { alignItems: "center", aspectRatio: 1, justifyContent: "center", width: "14.285714%" },
  dayLabel: { color: tokens.color.text, fontSize: 15, fontWeight: "600" },
  dayLabelSelected: { color: tokens.color.white },
  daySelected: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.pill },
  grid: { flexDirection: "row", flexWrap: "wrap", marginTop: tokens.spacing.sm },
  jumpButton: { alignItems: "center", backgroundColor: tokens.color.primary, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.xs, height: tokens.size.touchTarget, justifyContent: "center", paddingHorizontal: tokens.spacing.md },
  jumpButtonLabel: { color: tokens.color.white, fontSize: 14, fontWeight: "700" },
  jumpControls: { alignItems: "flex-end", flexDirection: "row", gap: tokens.spacing.sm },
  jumpError: { color: tokens.color.danger, fontSize: 13, marginTop: tokens.spacing.sm },
  jumpField: { flex: 1, gap: tokens.spacing.xxs },
  jumpInput: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, fontSize: 16, height: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.sm },
  jumpLabel: { color: tokens.color.muted, fontSize: 12, fontWeight: "700" },
  monthButton: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  monthControls: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginBottom: tokens.spacing.lg },
  monthLabel: { color: tokens.color.text, fontSize: 18, fontWeight: "700" },
  overlay: { backgroundColor: "rgba(23, 27, 48, 0.42)", flex: 1, justifyContent: "flex-end" },
  overlayTablet: { alignItems: "center", justifyContent: "center", padding: tokens.spacing.lg },
  sheet: { backgroundColor: tokens.color.white, borderTopLeftRadius: tokens.radius.xl, borderTopRightRadius: tokens.radius.xl, padding: tokens.spacing.lg },
  modalCardTablet: { borderRadius: tokens.radius.xl, maxWidth: 420, width: "100%" },
  sheetHeader: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginBottom: tokens.spacing.md },
  sheetTitle: { color: tokens.color.text, fontSize: 20, fontWeight: "800" },
  trigger: { alignItems: "center", borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  weekday: { color: tokens.color.muted, fontSize: 12, fontWeight: "700", paddingBottom: tokens.spacing.xs, textAlign: "center", width: "14.285714%" }
});
