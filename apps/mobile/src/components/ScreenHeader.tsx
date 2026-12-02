import type { ReactNode } from "react";
import { ArrowLeft } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./ScreenHeader.styles";

type ScreenHeaderProps = {
  title: string;
  subtitle?: string;
  onBack?: () => void;
  backLabel?: string;
  right?: ReactNode;
};

/** One header per screen: optional back, a single title (never repeated below), optional action. */
export function ScreenHeader({ title, subtitle, onBack, backLabel = "Quay lại", right }: ScreenHeaderProps) {
  return (
    <View style={styles.row}>
      {onBack ? (
        <Pressable accessibilityLabel={backLabel} accessibilityRole="button" hitSlop={8} onPress={onBack} style={styles.back}>
          <ArrowLeft color={tokens.color.ink} size={20} strokeWidth={1.9} />
        </Pressable>
      ) : null}
      <View style={styles.copy}>
        <Text accessibilityRole="header" numberOfLines={1} style={styles.title}>{title}</Text>
        {subtitle ? <Text numberOfLines={1} style={styles.subtitle}>{subtitle}</Text> : null}
      </View>
      {right ? <View style={styles.right}>{right}</View> : null}
    </View>
  );
}
