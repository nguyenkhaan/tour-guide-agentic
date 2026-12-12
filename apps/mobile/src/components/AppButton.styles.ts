import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const variantStyles = StyleSheet.create({
  primary: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.roamBlue,
    ...tokens.shadow.cta
  },
  tonal: {
    backgroundColor: tokens.color.roamBlueWash,
    borderColor: tokens.color.roamBlueWash,
    minHeight: 52
  },
  lime: {
    backgroundColor: tokens.color.roamBlueWash,
    borderColor: tokens.color.roamBlueWash
  },
  green: {
    backgroundColor: tokens.color.verifiedGreen,
    borderColor: tokens.color.verifiedGreen
  },
  outline: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderWidth: 1,
    minHeight: 52
  },
  // `.btn-outline` with `color: var(--bad)` (logout, destructive entry points)
  dangerOutline: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderWidth: 1,
    minHeight: 52
  },
  soft: {
    backgroundColor: tokens.color.roamBlueWash,
    borderColor: tokens.color.roamBlueWash,
    minHeight: 52
  },
  ghost: {
    backgroundColor: "transparent",
    borderColor: "transparent"
  },
  danger: {
    backgroundColor: tokens.color.alertRed,
    borderColor: tokens.color.alertRed
  },
  text: {
    backgroundColor: "transparent",
    borderColor: "transparent",
    minHeight: 48,
    paddingHorizontal: 12
  }
});

export const labelStyles = StyleSheet.create({
  primary: { color: tokens.color.white },
  tonal: { color: tokens.color.roamBlue },
  lime: { color: tokens.color.roamBlue },
  green: { color: tokens.color.white },
  outline: { color: tokens.color.inkSoft },
  dangerOutline: { color: tokens.color.alertRed },
  soft: { color: tokens.color.roamBlue },
  ghost: { color: tokens.color.roamBlue },
  danger: { color: tokens.color.white },
  text: { color: tokens.color.roamBlue }
});

export const sizeStyles = StyleSheet.create({
  md: { minHeight: 56, paddingHorizontal: tokens.spacing.lg },
  sm: { borderRadius: tokens.radius.sm, minHeight: 40, paddingHorizontal: tokens.spacing.md },
  compact: { borderRadius: tokens.radius.sm, height: 36, paddingHorizontal: 14 },
  chip: { borderRadius: tokens.radius.sm, height: 32, paddingHorizontal: 12 }
});

export const sizeLabelStyles = StyleSheet.create({
  md: { fontSize: tokens.type.button, lineHeight: 24 },
  sm: { fontSize: tokens.type.supporting, lineHeight: 20 },
  compact: { fontSize: tokens.type.meta, lineHeight: 18 },
  chip: { fontSize: tokens.type.small, lineHeight: 16 }
});

export const styles = StyleSheet.create({
  button: {
    alignItems: "center",
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    justifyContent: "center"
  },
  compactTarget: {
    alignItems: "center",
    flexShrink: 1,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    minWidth: tokens.size.touchTarget
  },
  compactOutline: { borderWidth: 1 },
  compactBorderless: { borderWidth: 0 },
  compactPressed: { opacity: 0.78 },
  content: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10,
    justifyContent: "center",
    maxWidth: "100%"
  },
  disabled: { opacity: 0.48 },
  solidDisabled: {
    backgroundColor: tokens.color.mistTrack,
    borderColor: tokens.color.mistTrack,
    elevation: 0,
    shadowOpacity: 0
  },
  solidDisabledLabel: { color: tokens.color.slate },
  fullWidth: { alignSelf: "stretch" },
  label: {
    flexShrink: 1,
    fontFamily: tokens.font.bold,
    textAlign: "center"
  },
  pressed: { opacity: 0.88, transform: [{ scale: 0.98 }] },
  primaryPressed: {
    backgroundColor: tokens.color.roamBlueDeep,
    borderColor: tokens.color.roamBlueDeep,
    transform: [{ scale: 0.98 }]
  }
});
