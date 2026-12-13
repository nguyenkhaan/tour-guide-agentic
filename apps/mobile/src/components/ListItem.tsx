import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { ReactNode } from "react";
import { Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { tokens } from "../theme/tokens";
import { MonoLabel } from "./MonoLabel";
import { styles } from "./ListItem.styles";

type ListItemProps = {
  title: string;
  caption?: string;
  /** Small mono label above the title (`<span class="mono">Điểm đến</span><b>…`). */
  eyebrow?: string;
  leading?: ReactNode;
  /** Trailing slot; `"chevron"` renders the faint `.li .end` chevron. */
  end?: ReactNode | "chevron";
  /** Ink row with lime accents (`.li` with `background:var(--ink)`). */
  dark?: boolean;
  danger?: boolean;
  onPress?: () => void;
  onLongPress?: () => void;
  accessibilityLabel?: string;
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
  children?: ReactNode;
  testID?: string;
};

/** List row matching 00-bo-nhan-dien `.li`: leading icon/photo, bold title, muted caption, trailing slot. */
export function ListItem({ title, caption, eyebrow, leading, end, dark = false, danger = false, onPress, onLongPress, accessibilityLabel, accessibilityHint, style, children, testID }: ListItemProps) {
  const trailing = end === "chevron"
    ? <MaterialIcons color={dark ? tokens.color.white : tokens.color.slateFaint} name="chevron-right" size={20} />
    : end;
  const body = (
    <>
      {leading}
      <View style={styles.copy}>
        {eyebrow ? <MonoLabel style={styles.eyebrow}>{eyebrow}</MonoLabel> : null}
        <Text numberOfLines={2} style={[styles.title, dark && styles.titleDark, danger && styles.danger]}>{title}</Text>
        {caption ? <Text style={[styles.caption, dark && styles.captionDark]}>{caption}</Text> : null}
        {children}
      </View>
      {trailing ? <View style={styles.end}>{trailing}</View> : null}
    </>
  );
  if (!onPress && !onLongPress) return <View style={[styles.row, dark && styles.dark, style]} testID={testID}>{body}</View>;
  return (
    <Pressable
      accessibilityHint={accessibilityHint ?? caption}
      accessibilityLabel={accessibilityLabel ?? title}
      accessibilityRole="button"
      onLongPress={onLongPress}
      onPress={onPress}
      style={({ pressed }) => [styles.row, dark && styles.dark, style, pressed && styles.pressed]}
      testID={testID}
    >
      {body}
    </Pressable>
  );
}
