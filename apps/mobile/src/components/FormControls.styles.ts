import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  backHit: {
    alignItems: "center",
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  back: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    height: 40,
    justifyContent: "center",
    width: 40,
    ...tokens.shadow.hairline
  },
  chip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    maxWidth: "100%",
    minHeight: 40,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 8
  },
  chipLabel: {
    color: tokens.color.inkSoft,
    flexShrink: 1,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  chipLabelSelected: { color: tokens.color.white },
  chipDisabled: { opacity: 0.5 },
  chipSelected: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.roamBlue
  },
  errorRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
    marginTop: 2
  },
  error: {
    color: tokens.color.alertRed,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16
  },
  errorGlass: {
    color: tokens.color.glassErrorText,
    fontFamily: tokens.font.semibold,
    marginHorizontal: 4
  },
  field: { gap: 6 },
  glassRing: {
    borderColor: "transparent",
    borderRadius: tokens.radius.md + 4,
    borderWidth: 2,
    padding: 2
  },
  glassRingError: { borderColor: tokens.color.glassErrorBorder },
  glassRingFocused: { borderColor: tokens.color.roamBlueLight },
  hint: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.caption,
    lineHeight: 16
  },
  hintGlass: { color: "rgba(255,255,255,0.85)" },
  input: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.body,
    lineHeight: 22,
    minHeight: 52,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 12
  },
  inputContainer: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    minHeight: 52
  },
  inputContainerDefault: { borderColor: tokens.color.mistTrack },
  inputContainerGlass: { borderColor: "transparent" },
  inputError: { borderColor: tokens.color.alertRed },
  inputFocused: { borderColor: tokens.color.roamBlue, borderWidth: 2 },
  inputWithLeadingIcon: { paddingLeft: 0 },
  label: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.meta,
    lineHeight: 18
  },
  leadingIcon: {
    alignItems: "center",
    height: 52,
    justifyContent: "center",
    paddingLeft: tokens.spacing.md,
    width: 44
  },
  multiline: { minHeight: 96, paddingTop: 14, textAlignVertical: "top" },
  passwordInput: { paddingRight: tokens.spacing.xs },
  passwordToggle: {
    alignItems: "center",
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  pressed: { opacity: 0.85 }
});
