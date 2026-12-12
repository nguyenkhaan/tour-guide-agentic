import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { ReactNode } from "react";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./ScreenHeader.styles";

type ScreenHeaderProps = {
  title: string;
  subtitle?: string;
  onBack?: () => void;
  backLabel?: string;
  right?: ReactNode;
  variant?: "default" | "centered" | "large";
};

/** One header per screen: matches `.tab-head` (`large`) and `.topbar` (`default`/`centered`) in 09-kit.html. */
export function ScreenHeader({ title, subtitle, onBack, backLabel = "Quay lại", right, variant = "default" }: ScreenHeaderProps) {
  if (variant === "large") {
    return (
      <View style={styles.largeWrap}>
        <View style={styles.largeRow}>
          {onBack ? <BackButton label={backLabel} onPress={onBack} /> : null}
          <Text accessibilityRole="header" numberOfLines={1} style={styles.largeTitle}>{title}</Text>
          {right ? <View style={styles.right}>{right}</View> : null}
        </View>
        {subtitle ? <Text style={styles.largeSubtitle}>{subtitle}</Text> : null}
      </View>
    );
  }
  const centered = variant === "centered";
  return (
    <View style={[styles.row, centered && styles.rowCentered]}>
      {onBack ? <BackButton label={backLabel} onPress={onBack} /> : centered && right ? <View style={styles.spacer} /> : null}
      <View style={[styles.copy, centered && styles.copyCentered]}>
        {subtitle ? <Text numberOfLines={1} style={styles.subtitle}>{subtitle}</Text> : null}
        <Text accessibilityRole="header" numberOfLines={1} style={[styles.title, centered && styles.titleCentered]}>{title}</Text>
      </View>
      {right ? <View style={styles.right}>{right}</View> : centered && onBack ? <View style={styles.spacer} /> : null}
    </View>
  );
}

function BackButton({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <Pressable accessibilityLabel={label} accessibilityRole="button" hitSlop={4} onPress={onPress} style={styles.backHit}>
      <View style={styles.back}>
        <MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} />
      </View>
    </Pressable>
  );
}
