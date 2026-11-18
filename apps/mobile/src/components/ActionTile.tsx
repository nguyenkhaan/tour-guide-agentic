import type { LucideIcon } from "lucide-react-native";
import { Pressable, Text } from "react-native";

import { IconBadge, type IconTone } from "./IconBadge";
import { styles } from "./ActionTile.styles";

type ActionTileProps = { Icon: LucideIcon; label: string; caption?: string; tone?: IconTone; onPress: () => void; testID?: string };

/** Icon + label quick action; the icon restates the label so it reads at a glance. */
export function ActionTile({ Icon, label, caption, tone = "primary", onPress, testID }: ActionTileProps) {
  return (
    <Pressable accessibilityLabel={caption ? `${label}. ${caption}` : label} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.tile, pressed && styles.pressed]} testID={testID}>
      <IconBadge Icon={Icon} tone={tone} />
      <Text numberOfLines={2} style={styles.label}>{label}</Text>
      {caption ? <Text numberOfLines={2} style={styles.caption}>{caption}</Text> : null}
    </Pressable>
  );
}
