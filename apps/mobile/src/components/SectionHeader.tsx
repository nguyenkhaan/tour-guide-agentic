import type { LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./SectionHeader.styles";

/** `spaced` applies the `.sec` rhythm (30px above, 14px below) for screens laid out without gaps. */
type SectionHeaderProps = { title: string; Icon?: LucideIcon; actionLabel?: string; onAction?: () => void; spaced?: boolean; testID?: string };

export function SectionHeader({ title, Icon, actionLabel, onAction, spaced = false, testID }: SectionHeaderProps) {
  return (
    <View style={[styles.row, spaced && styles.spaced]} testID={testID}>
      <View style={styles.titleRow}>
        {Icon ? <Icon color={tokens.color.green} size={18} strokeWidth={2.1} /> : null}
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
