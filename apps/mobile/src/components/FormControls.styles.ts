import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  back: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  chip: { alignItems: "center", borderColor: tokens.color.border, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, justifyContent: "center", maxWidth: "100%", minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md, paddingVertical: 10 },
  chipLabel: { color: tokens.color.textSecondary, flexShrink: 1, fontSize: tokens.type.supporting },
  chipLabelSelected: { color: tokens.color.primary, fontWeight: "600" },
  chipSelected: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.borderIndigo },
  error: { color: tokens.color.danger, fontSize: tokens.type.meta, marginTop: tokens.spacing.xs },
  field: { gap: tokens.spacing.xs },
  hint: { color: tokens.color.muted, fontSize: tokens.type.meta },
  input: { color: tokens.color.text, flex: 1, fontSize: tokens.type.body, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md, paddingVertical: 12 },
  inputContainer: { alignItems: "center", borderColor: tokens.color.border, borderRadius: tokens.radius.md, backgroundColor: tokens.color.surface, borderWidth: 1, flexDirection: "row", minHeight: tokens.size.touchTarget },
  inputError: { borderColor: tokens.color.danger },
  inputWithLeadingIcon: { paddingLeft: 0 },
  label: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "600" },
  leadingIcon: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", paddingLeft: tokens.spacing.md, width: 48 },
  multiline: { minHeight: 112, textAlignVertical: "top" },
  passwordInput: { paddingRight: tokens.spacing.xs },
  passwordToggle: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  pressed: { opacity: 0.8 }
});
