import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  active: { color: tokens.color.primary },
  container: { backgroundColor: tokens.color.white, borderTopColor: tokens.color.border, borderTopWidth: StyleSheet.hairlineWidth, flexDirection: "row", minHeight: tokens.size.footer },
  label: { color: tokens.color.muted, fontSize: 11, fontWeight: "600" },
  tab: { alignItems: "center", flex: 1, gap: tokens.spacing.xxs, justifyContent: "center" }
});
