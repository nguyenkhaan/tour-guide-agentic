import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl },
  // The photo runs under the status bar (`.scroll.flush`).
  flush: { paddingTop: 0 },
  notice: { marginTop: 14 },
  firstAction: { marginTop: 18 },
  action: { marginTop: 10 },
  limeIcon: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: tokens.radius.icon, height: 46, justifyContent: "center", width: 46 },
  sources: { gap: 12 },
  sourceIndex: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.iconSm, height: 38, justifyContent: "center", width: 38 },
  sourceIndexText: { color: tokens.color.ink, fontFamily: tokens.font.monoSemibold, fontSize: 13 }
});
