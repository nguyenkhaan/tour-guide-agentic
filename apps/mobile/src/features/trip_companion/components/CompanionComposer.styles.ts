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
    backgroundColor: tokens.color.surface
  },
  row: { flexDirection: "row", alignItems: "flex-end", gap: tokens.spacing.sm },
  input: {
    flex: 1,
    minWidth: 0,
    minHeight: INPUT_MIN_HEIGHT,
    maxHeight: INPUT_MAX_HEIGHT,
    paddingHorizontal: 14,
    paddingTop: 12,
    paddingBottom: 12,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: tokens.color.borderSubtle,
    backgroundColor: tokens.color.subtle,
    color: tokens.color.text,
    fontSize: 15,
    lineHeight: INPUT_LINE_HEIGHT
  },
  button: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center" },
  send: { backgroundColor: tokens.color.primary },
  sendDisabled: { backgroundColor: tokens.color.borderStrong },
  stop: { backgroundColor: tokens.color.textStrong },
  stopping: { backgroundColor: tokens.color.textStrong, opacity: 0.6 },
  pressed: { opacity: 0.85 },
  counter: { alignSelf: "flex-end", fontSize: 12, color: tokens.color.muted, paddingRight: 52 }
});
