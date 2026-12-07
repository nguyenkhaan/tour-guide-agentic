import { ArrowUpRight, type LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { IconBadge, type IconTone } from "./IconBadge";
import { styles } from "./ActionTile.styles";

type ActionTileProps = { Icon: LucideIcon; label: string; caption?: string; tone?: IconTone; onPress: () => void; testID?: string };

/** Icon + label quick action; the icon restates the label so it reads at a glance. */
export function ActionTile({ Icon, label, caption, tone = "primary", onPress, testID }: ActionTileProps) {
  return (
    <Pressable
      accessibilityLabel={caption ? `${label}. ${caption}` : label}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.tile, pressed && styles.pressed]}
      testID={testID}
    >
      <View importantForAccessibility="no" style={styles.topRow}>
        <IconBadge Icon={Icon} tone={tone} />
        <ArrowUpRight color={tokens.color.faint} size={16} strokeWidth={1.9} />
      </View>
      <View style={styles.copy}>
        <Text numberOfLines={2} style={styles.label}>{label}</Text>
        {caption ? <Text numberOfLines={2} style={styles.caption}>{caption}</Text> : null}
      </View>
    </Pressable>
  );
}
