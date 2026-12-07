import type { LucideIcon } from "lucide-react-native";
import { Text, View, type StyleProp, type ViewStyle } from "react-native";

import { badgeLabelStyles, badgeToneStyles, badgeTextColors, styles } from "./Badge.styles";

export type BadgeTone = "green" | "lime" | "clay" | "red" | "neutral" | "sky" | "white" | "ink";

type BadgeProps = {
  label: string;
  tone?: BadgeTone;
  Icon?: LucideIcon;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/** Compact pill badge matching 00-bo-nhan-dien (.badge / .b-*). */
export function Badge({ label, tone = "neutral", Icon, style, testID }: BadgeProps) {
  return (
    <View style={[styles.badge, badgeToneStyles[tone], style]} testID={testID}>
      {Icon ? (
        <View importantForAccessibility="no">
          <Icon color={badgeTextColors[tone]} size={13} strokeWidth={2} />
        </View>
      ) : null}
      <Text numberOfLines={1} style={[styles.label, badgeLabelStyles[tone]]}>{label}</Text>
    </View>
  );
}

