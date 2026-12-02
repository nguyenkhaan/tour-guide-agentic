import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  back: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  chip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    maxWidth: "100%",
    minHeight: 40,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 8
  },
  chipLabel: {
    color: tokens.color.ink,
    flexShrink: 1,
    fontFamily: tokens.font.semibold,
    fontSize: 13.5
  },
  chipLabelSelected: { color: tokens.color.white },
  chipSelected: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  error: {
    color: tokens.color.red,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.small,
    marginTop: 2
  },
  errorGlass: {
    color: tokens.color.glassErrorText,
    fontFamily: tokens.font.semibold,
    marginHorizontal: 4
  },
  field: { gap: 6 },
  glassRing: {
    borderColor: "transparent",
    borderRadius: tokens.radius.input + 4,
    borderWidth: 2,
    padding: 2
  },
  glassRingError: { borderColor: tokens.color.glassErrorBorder },
  glassRingFocused: { borderColor: tokens.color.lime },
  hint: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small },
  hintGlass: { color: "rgba(255,255,255,0.8)" },
  input: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.body,
    minHeight: 54,
    paddingHorizontal: 18,
    paddingVertical: 12
  },
  inputContainer: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.input,
    borderWidth: 1.5,
    flexDirection: "row",
    minHeight: 54
  },
  inputContainerDefault: { borderColor: tokens.color.line },
  inputContainerGlass: { borderColor: "transparent" },
  inputError: { borderColor: tokens.color.red },
  inputFocused: { borderColor: tokens.color.ink },
  inputWithLeadingIcon: { paddingLeft: 0 },
  label: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.meta
  },
  leadingIcon: {
    alignItems: "center",
    height: 54,
    justifyContent: "center",
    paddingLeft: 18,
    width: 44
  },
  multiline: { minHeight: 96, paddingTop: 16, textAlignVertical: "top" },
  passwordInput: { paddingRight: tokens.spacing.xs },
  passwordToggle: {
    alignItems: "center",
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  pressed: { opacity: 0.85 }
});
