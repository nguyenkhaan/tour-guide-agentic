import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  tile: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexBasis: "47%", flexGrow: 1, gap: tokens.spacing.sm, minHeight: 104, minWidth: 140, padding: tokens.spacing.md },
  pressed: { backgroundColor: tokens.color.subtle },
  label: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "700" },
  caption: { color: tokens.color.muted, fontSize: tokens.type.meta, lineHeight: 19 }
});
