import type { ReactNode } from "react";
import { ScrollView, View, type ViewStyle } from "react-native";
import { SafeAreaView, type Edge } from "react-native-safe-area-context";

import { styles } from "./AppScreen.styles";

type AppScreenProps = {
  children: ReactNode;
  scroll?: boolean;
  style?: ViewStyle;
  footer?: ReactNode;
  /** Screens that manage their own bottom inset (e.g. a chat composer above the keyboard) pass ["top"]. */
  edges?: Edge[];
};

export function AppScreen({ children, scroll = true, style, footer, edges = ["top", "bottom"] }: AppScreenProps) {
  const content = scroll ? (
    <ScrollView
      contentContainerStyle={[styles.scrollContent, style]}
      keyboardShouldPersistTaps="handled"
    >
      {children}
    </ScrollView>
  ) : (
    <View style={[styles.fill, style]}>{children}</View>
  );

  return (
    <SafeAreaView edges={edges} style={styles.safeArea}>
      {content}
      {footer}
    </SafeAreaView>
  );
}
