import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  active: { color: tokens.color.primary },
  container: { backgroundColor: tokens.color.white, borderTopColor: tokens.color.borderLight, borderTopWidth: StyleSheet.hairlineWidth, flexDirection: "row", minHeight: tokens.size.footer, paddingHorizontal: tokens.spacing.xs },
  guideIconWrap: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, height: 34, justifyContent: "center", width: 52 },
  guideIconWrapActive: { backgroundColor: tokens.color.infoSurfaceBright },
  iconWrap: { alignItems: "center", height: 34, justifyContent: "center", width: 52 },
  label: { color: tokens.color.muted, fontSize: 11, fontWeight: "600" },
  tab: { alignItems: "center", flex: 1, gap: tokens.spacing.xxs, justifyContent: "center", minHeight: tokens.size.touchTarget },
  guideTab: { transform: [{ translateY: -2 }] }
});
