import type { ReactNode } from "react";
import { View, type StyleProp, type ViewStyle } from "react-native";

import { styles } from "./SurfaceCard.styles";

type SurfaceCardProps = {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/** Elevated white card container matching the 00-bo-nhan-dien card token (24px radius, subtle shadow). */
export function SurfaceCard({ children, style, testID }: SurfaceCardProps) {
  return (
    <View style={[styles.card, style]} testID={testID}>
      {children}
    </View>
  );
}

