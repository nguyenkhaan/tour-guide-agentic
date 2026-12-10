import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  closeButton: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  day: { alignItems: "center", aspectRatio: 1, justifyContent: "center", width: "14.285714%" },
  dayLabel: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 15 },
  dayLabelSelected: { color: tokens.color.white },
  dayLabelDisabled: { color: tokens.color.faint },
  daySelected: { backgroundColor: tokens.color.green, borderRadius: tokens.radius.pill },
  grid: { flexDirection: "row", flexWrap: "wrap", marginTop: tokens.spacing.sm },
  jumpButton: {
    alignItems: "center",
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: tokens.spacing.xs,
    height: tokens.size.touchTarget,
    justifyContent: "center",
    paddingHorizontal: tokens.spacing.md
  },
  jumpButtonLabel: { color: tokens.color.white, fontFamily: tokens.font.semibold, fontSize: 14 },
  jumpControls: { alignItems: "flex-end", flexDirection: "row", gap: tokens.spacing.sm },
  jumpError: { color: tokens.color.red, fontFamily: tokens.font.medium, fontSize: 13, marginTop: tokens.spacing.sm },
  jumpField: { flex: 1, gap: tokens.spacing.xxs },
  jumpInput: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.input,
    borderWidth: 1.5,
    color: tokens.color.ink,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 15,
    height: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  jumpLabel: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 11,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  modalCardTablet: { borderRadius: tokens.radius.xl, maxWidth: 400, width: "100%" },
  monthButton: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  monthButtonDisabled: { opacity: 0.5 },
  monthControls: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginBottom: tokens.spacing.md },
  monthLabel: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 18 },
  overlay: { backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "flex-end" },
  overlayTablet: { alignItems: "center", justifyContent: "center", padding: tokens.spacing.lg },
  sheet: {
    backgroundColor: tokens.color.bg,
    borderTopLeftRadius: tokens.radius.sheet,
    borderTopRightRadius: tokens.radius.sheet,
    padding: tokens.spacing.lg
  },
  sheetHeader: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginBottom: tokens.spacing.md },
  sheetTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: 20 },
  trigger: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.input,
    borderWidth: 1.5,
    height: 54,
    justifyContent: "center",
    width: 54
  },
  weekday: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 11,
    paddingBottom: tokens.spacing.xs,
    textAlign: "center",
    width: "14.285714%"
  }
});
