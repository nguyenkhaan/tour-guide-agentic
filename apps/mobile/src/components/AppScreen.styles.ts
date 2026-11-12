import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: tokens.color.background },
  fill: { flex: 1 },
  scrollContent: { flexGrow: 1, padding: tokens.spacing.md }
});
