import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const variantStyles = StyleSheet.create({
  primary: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  lime: { backgroundColor: tokens.color.lime, borderColor: tokens.color.lime },
  green: { backgroundColor: tokens.color.green, borderColor: tokens.color.green },
  outline: { backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderWidth: 1.5 },
  soft: { backgroundColor: tokens.color.sunk, borderColor: tokens.color.sunk },
  ghost: { backgroundColor: tokens.color.sunk, borderColor: tokens.color.sunk },
  danger: { backgroundColor: tokens.color.redSoft, borderColor: tokens.color.redSoft },
  text: { backgroundColor: "transparent", borderColor: "transparent" }
});

export const labelStyles = StyleSheet.create({
  primary: { color: tokens.color.white },
  lime: { color: tokens.color.ink },
  green: { color: tokens.color.white },
  outline: { color: tokens.color.ink },
  soft: { color: tokens.color.ink },
  ghost: { color: tokens.color.ink },
  danger: { color: tokens.color.red },
  text: { color: tokens.color.muted }
});

export const sizeStyles = StyleSheet.create({
  md: { minHeight: 54, paddingHorizontal: tokens.spacing.lg },
  sm: { minHeight: 42, paddingHorizontal: 18 },
  compact: { height: 36, paddingHorizontal: 14 },
  chip: { height: 30, paddingHorizontal: 10 }
});

export const sizeLabelStyles = StyleSheet.create({
  md: { fontSize: tokens.type.body },
  sm: { fontSize: 13.5 },
  compact: { fontSize: 13 },
  chip: { fontSize: 12.5 }
});

export const styles = StyleSheet.create({
  button: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    justifyContent: "center"
  },
  compactTarget: {
    alignItems: "center",
    flexShrink: 1,
    justifyContent: "center",
    minHeight: 44,
    minWidth: 44
  },
  compactOutline: { borderWidth: 1 },
  compactBorderless: { borderWidth: 0 },
  compactPressed: { opacity: 0.75 },
  content: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.sm,
    justifyContent: "center",
    maxWidth: "100%"
  },
  disabled: { opacity: 0.48 },
  solidDisabled: {
    backgroundColor: tokens.color.disabled,
    borderColor: tokens.color.disabled
  },
  solidDisabledLabel: { color: tokens.color.white },
  fullWidth: { alignSelf: "stretch" },
  label: {
    flexShrink: 1,
    fontFamily: tokens.font.semibold,
    textAlign: "center"
  },
  pressed: { opacity: 0.85, transform: [{ scale: 0.985 }] }
});
