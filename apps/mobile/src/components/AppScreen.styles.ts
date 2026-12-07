import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: tokens.color.background },
  fill: { flex: 1 },
  // `.scroll{padding:10px 20px 28px}`
  scrollContent: { flexGrow: 1, paddingBottom: 28, paddingHorizontal: 20, paddingTop: 10 }
});
