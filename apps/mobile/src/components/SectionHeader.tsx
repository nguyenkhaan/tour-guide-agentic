import { Pressable, Text, View } from "react-native";

import type { AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./SectionHeader.styles";

/** `spaced` applies the section rhythm for screens laid out without gaps. */
type SectionHeaderProps = { title: string; Icon?: AppIcon; actionLabel?: string; onAction?: () => void; spaced?: boolean; testID?: string };

export function SectionHeader({ title, Icon, actionLabel, onAction, spaced = false, testID }: SectionHeaderProps) {
  return (
    <View style={[styles.row, spaced && styles.spaced]} testID={testID}>
      <View style={styles.titleRow}>
        {Icon ? <Icon color={tokens.color.roamBlue} size={18} strokeWidth={2.1} /> : null}
        <Text accessibilityRole="header" numberOfLines={1} style={styles.title}>{title}</Text>
      </View>
      {actionLabel && onAction ? (
        <Pressable accessibilityRole="button" hitSlop={10} onPress={onAction} style={styles.action}>
          <Text style={styles.actionText}>{actionLabel}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}
