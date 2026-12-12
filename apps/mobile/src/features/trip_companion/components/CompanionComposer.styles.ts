import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const INPUT_LINE_HEIGHT = 20;
export const INPUT_MIN_HEIGHT = 44;
// Five lines of text plus vertical padding, then the input scrolls internally.
export const INPUT_MAX_HEIGHT = 5 * INPUT_LINE_HEIGHT + 24;

export const styles = StyleSheet.create({
  // Floating pill composer (`.composer`): white pill, lime mic left, ink send right.
  wrap: { gap: 4, paddingHorizontal: 12, paddingTop: 6 },
  row: { alignItems: "flex-end", backgroundColor: tokens.color.card, borderRadius: 28, flexDirection: "row", gap: 6, padding: 6, ...tokens.shadow.floating },
  input: {
    flex: 1,
    minWidth: 0,
    minHeight: INPUT_MIN_HEIGHT,
    maxHeight: INPUT_MAX_HEIGHT,
    paddingHorizontal: 8,
    paddingTop: 12,
    paddingBottom: 12,
    color: tokens.color.ink,
    fontFamily: tokens.font.regular,
    fontSize: 14,
    lineHeight: INPUT_LINE_HEIGHT
  },
  button: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center" },
  send: { backgroundColor: tokens.color.roamBlue, ...tokens.shadow.cta },
  sendDisabled: { backgroundColor: tokens.color.roamBlue, opacity: 0.45 },
  stop: { backgroundColor: tokens.color.alertRed },
  stopping: { backgroundColor: tokens.color.alertRed, opacity: 0.6 },
  pressed: { opacity: 0.85 },
  counter: { alignSelf: "flex-end", fontFamily: tokens.font.monoMedium, fontSize: 12, color: tokens.color.muted, paddingRight: 8 }
});
