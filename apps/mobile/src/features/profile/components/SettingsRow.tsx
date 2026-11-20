import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react-native";
import { ChevronRight } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { IconBadge, type IconTone } from "../../../components/IconBadge";
import { tokens } from "../../../theme/tokens";
import { styles } from "./SettingsRow.styles";

type SettingsRowProps = {
  Icon: LucideIcon;
  label: string;
  caption?: string;
  tone?: IconTone;
  danger?: boolean;
  onPress?: () => void;
  right?: ReactNode;
  testID?: string;
};

/** Settings/menu row: meaning-bearing icon + label + caption, then a chevron (navigates) or a control. */
export function SettingsRow({ Icon, label, caption, tone = "primary", danger = false, onPress, right, testID }: SettingsRowProps) {
  const body = (
    <>
      <IconBadge Icon={Icon} size="sm" tone={danger ? "danger" : tone} />
      <View style={styles.copy}>
        <Text numberOfLines={2} style={[styles.label, danger && styles.danger]}>{label}</Text>
        {caption ? <Text numberOfLines={2} style={styles.caption}>{caption}</Text> : null}
      </View>
      {right ?? (onPress ? <ChevronRight color={danger ? tokens.color.danger : tokens.color.muted} size={20} /> : null)}
    </>
  );
  if (!onPress) return <View style={styles.row} testID={testID}>{body}</View>;
  return (
    <Pressable accessibilityHint={caption} accessibilityLabel={label} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.row, pressed && styles.pressed]} testID={testID}>
      {body}
    </Pressable>
  );
}
