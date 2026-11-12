import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  back: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  chip: { borderColor: tokens.color.border, borderRadius: tokens.radius.pill, borderWidth: 1, paddingHorizontal: tokens.spacing.md, paddingVertical: 10 },
  chipLabel: { color: tokens.color.muted, fontSize: 14 },
  chipLabelSelected: { color: tokens.color.primary, fontWeight: "600" },
  chipSelected: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primarySoft },
  error: { color: tokens.color.danger, fontSize: 13, marginTop: tokens.spacing.xs },
  field: { gap: tokens.spacing.xs },
  hint: { color: tokens.color.muted, fontSize: 13 },
  input: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, fontSize: 16, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md, paddingVertical: 12 },
  inputError: { borderColor: tokens.color.danger },
  label: { color: tokens.color.text, fontSize: 15, fontWeight: "600" },
  multiline: { minHeight: 112, textAlignVertical: "top" },
  pressed: { opacity: 0.8 }
});
