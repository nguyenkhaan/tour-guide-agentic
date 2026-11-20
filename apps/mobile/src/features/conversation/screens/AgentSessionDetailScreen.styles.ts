import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  keyboard: { flex: 1 },
  banner: { paddingBottom: tokens.spacing.xs, paddingHorizontal: tokens.spacing.md },
  scroll: { flex: 1 },
  messages: { flexGrow: 1, gap: 12, paddingBottom: tokens.spacing.md, paddingHorizontal: tokens.spacing.md, paddingTop: tokens.spacing.sm }
});
