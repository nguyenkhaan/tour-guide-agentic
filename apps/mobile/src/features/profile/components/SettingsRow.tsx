import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { ReactNode } from "react";
import { Pressable, Text, View } from "react-native";

import type { MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { styles } from "./SettingsRow.styles";

export type SettingsTone = "blue" | "ok" | "lagoon" | "mist" | "bad";

type SettingsRowProps = {
  icon: MaterialIconName;
  label: string;
  caption?: string;
  tone?: SettingsTone;
  /** Shown before the chevron (e.g. a count or "Demo" badge). */
  badge?: ReactNode;
  onPress?: () => void;
  /** Replaces the chevron with an inline control (e.g. a segmented switch). */
  right?: ReactNode;
  accessibilityLabel?: string;
  accessibilityState?: { expanded?: boolean };
  first?: boolean;
  testID?: string;
};

const toneColors: Record<SettingsTone, { bg: string; fg: string }> = {
  blue: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  ok: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen },
  lagoon: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  mist: { bg: tokens.color.mist, fg: tokens.color.slate },
  bad: { bg: tokens.color.alertWash, fg: tokens.color.alertRed }
};

/** `.group .gi` row from 08-profile.html: 44px icon tile, label + caption, badge, chevron or inline control. */
export function SettingsRow({ icon, label, caption, tone = "blue", badge, onPress, right, accessibilityLabel, accessibilityState, first = false, testID }: SettingsRowProps) {
  const colors = toneColors[tone];
  const body = (
    <>
      <View style={[styles.tile, { backgroundColor: colors.bg }]}><MaterialIcons color={colors.fg} name={icon} size={22} /></View>
      <View style={styles.copy}>
        <Text style={styles.label}>{label}</Text>
        {caption ? <Text style={styles.caption}>{caption}</Text> : null}
      </View>
      {badge}
      {right ?? (onPress ? <MaterialIcons color={tokens.color.slateFaint} name="chevron-right" size={20} /> : null)}
    </>
  );
  const rowStyle = [styles.row, !first && styles.divider];
  if (!onPress) return <View accessibilityLabel={accessibilityLabel} style={rowStyle} testID={testID}>{body}</View>;
  return (
    <Pressable accessibilityHint={caption} accessibilityLabel={accessibilityLabel ?? label} accessibilityRole="button" accessibilityState={accessibilityState} onPress={onPress} style={({ pressed }) => [...rowStyle, pressed && styles.pressed]} testID={testID}>
      {body}
    </Pressable>
  );
}

/** `.group`: white rounded card that stacks SettingsRow items with hairline dividers. */
export function SettingsGroup({ children }: { children: ReactNode }) {
  return <View style={styles.group}>{children}</View>;
}

/** `.badge.blue` / `.badge.warn` pill used inside a row. */
export function SettingsBadge({ label, tone = "blue" }: { label: string; tone?: "blue" | "warn" }) {
  return <View style={[styles.badge, tone === "warn" ? styles.badgeWarn : styles.badgeBlue]}>
    <Text style={[styles.badgeText, tone === "warn" ? styles.badgeWarnText : styles.badgeBlueText]}>{label}</Text>
  </View>;
}
