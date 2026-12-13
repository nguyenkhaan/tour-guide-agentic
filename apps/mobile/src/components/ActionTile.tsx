import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Pressable, Text, View } from "react-native";

import type { AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { IconBadge, type IconTone } from "./IconBadge";
import { styles } from "./ActionTile.styles";

type ActionTileProps = { Icon: AppIcon; label: string; caption?: string; tone?: IconTone; onPress: () => void; testID?: string };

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
        <MaterialIcons color={tokens.color.slateFaint} name="north-east" size={16} />
      </View>
      <View style={styles.copy}>
        <Text numberOfLines={2} style={styles.label}>{label}</Text>
        {caption ? <Text numberOfLines={2} style={styles.caption}>{caption}</Text> : null}
      </View>
    </Pressable>
  );
}
