import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  active: { color: tokens.color.primary, fontWeight: "800" },
  container: { backgroundColor: tokens.color.white, borderTopColor: tokens.color.borderLight, borderTopWidth: StyleSheet.hairlineWidth, flexDirection: "row", minHeight: tokens.size.footer, paddingBottom: tokens.spacing.xs, paddingHorizontal: tokens.spacing.xs, paddingTop: tokens.spacing.xs },
  iconWrap: { alignItems: "center", borderRadius: tokens.radius.pill, height: 32, justifyContent: "center", width: 52 },
  iconWrapActive: { backgroundColor: tokens.color.primarySoft },
  centerWrap: { backgroundColor: tokens.color.primarySoft, height: 38, marginTop: -6, width: 56 },
  centerWrapActive: { backgroundColor: tokens.color.primary },
  label: { color: tokens.color.muted, fontSize: 11, fontWeight: "600" },
  tab: { alignItems: "center", flex: 1, gap: 3, justifyContent: "center", minHeight: tokens.size.touchTarget, minWidth: 0 }
});
