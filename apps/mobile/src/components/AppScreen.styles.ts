import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: tokens.color.skyGround },
  fill: { flex: 1 },
  scrollContent: { flexGrow: 1, paddingBottom: 28, paddingHorizontal: tokens.spacing.lg, paddingTop: tokens.spacing.sm }
});
