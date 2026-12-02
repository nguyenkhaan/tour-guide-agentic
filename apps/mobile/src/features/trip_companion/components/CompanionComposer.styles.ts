import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const INPUT_LINE_HEIGHT = 20;
export const INPUT_MIN_HEIGHT = 44;
// Five lines of text plus vertical padding, then the input scrolls internally.
export const INPUT_MAX_HEIGHT = 5 * INPUT_LINE_HEIGHT + 24;

export const styles = StyleSheet.create({
  wrap: {
    gap: 4,
    paddingHorizontal: tokens.spacing.md,
    paddingTop: tokens.spacing.sm,
    borderTopWidth: 1,
    borderTopColor: tokens.color.borderSubtle,
    backgroundColor: tokens.color.bg
  },
  row: { flexDirection: "row", alignItems: "flex-end", gap: tokens.spacing.sm },
  input: {
    flex: 1,
    minWidth: 0,
    minHeight: INPUT_MIN_HEIGHT,
    maxHeight: INPUT_MAX_HEIGHT,
    paddingHorizontal: 16,
    paddingTop: 12,
    paddingBottom: 12,
    borderRadius: 24,
    borderWidth: 1,
    borderColor: tokens.color.borderSubtle,
    backgroundColor: tokens.color.surface,
    color: tokens.color.text,
    fontFamily: tokens.font.regular,
    fontSize: 15,
    lineHeight: INPUT_LINE_HEIGHT,
    ...tokens.shadow.card
  },
  button: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center" },
  send: { backgroundColor: tokens.color.ink },
  sendDisabled: { backgroundColor: tokens.color.borderStrong },
  stop: { backgroundColor: tokens.color.clay },
  stopping: { backgroundColor: tokens.color.clay, opacity: 0.6 },
  pressed: { opacity: 0.85 },
  counter: { alignSelf: "flex-end", fontFamily: tokens.font.monoMedium, fontSize: 12, color: tokens.color.muted, paddingRight: 52 }
});
