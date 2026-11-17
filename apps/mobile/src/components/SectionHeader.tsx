import type { LucideIcon } from "lucide-react-native";
import { ChevronRight } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./SectionHeader.styles";

type SectionHeaderProps = { title: string; Icon?: LucideIcon; actionLabel?: string; onAction?: () => void; testID?: string };

export function SectionHeader({ title, Icon, actionLabel, onAction, testID }: SectionHeaderProps) {
  return (
    <View style={styles.row} testID={testID}>
      <View style={styles.titleRow}>
        {Icon ? <Icon color={tokens.color.primary} size={18} strokeWidth={2.2} /> : null}
        <Text accessibilityRole="header" numberOfLines={1} style={styles.title}>{title}</Text>
      </View>
      {actionLabel && onAction ? (
        <Pressable accessibilityRole="button" hitSlop={10} onPress={onAction} style={styles.action}>
          <Text style={styles.actionText}>{actionLabel}</Text>
          <ChevronRight color={tokens.color.primary} size={16} />
        </Pressable>
      ) : null}
    </View>
  );
}
