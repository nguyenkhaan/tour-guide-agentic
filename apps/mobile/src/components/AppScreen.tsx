import type { ReactNode } from "react";
import { ScrollView, StyleSheet, View, type ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { tokens } from "../theme/tokens";

type AppScreenProps = {
  children: ReactNode;
  scroll?: boolean;
  style?: ViewStyle;
  footer?: ReactNode;
};

export function AppScreen({ children, scroll = true, style, footer }: AppScreenProps) {
  const content = scroll ? (
    <ScrollView contentContainerStyle={[styles.scrollContent, style]}>{children}</ScrollView>
  ) : (
    <View style={[styles.fill, style]}>{children}</View>
  );

  return (
    <SafeAreaView edges={["top", "bottom"]} style={styles.safeArea}>
      {content}
      {footer}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: tokens.color.background },
  fill: { flex: 1 },
  scrollContent: { flexGrow: 1, padding: tokens.spacing.md }
});
