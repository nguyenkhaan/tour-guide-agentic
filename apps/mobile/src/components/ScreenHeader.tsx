import type { ReactNode } from "react";
import { ChevronLeft } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./ScreenHeader.styles";

type ScreenHeaderProps = {
  title: string;
  /** Mono eyebrow above the title (`.top .tt small`); for `large` it is the muted description below. */
  subtitle?: string;
  onBack?: () => void;
  backLabel?: string;
  right?: ReactNode;
  /** `large` is the tab-root title (34px, `Hội thoại`, `Cẩm nang`); `centered` is the chat top bar. */
  variant?: "default" | "centered" | "large";
};

/** One header per screen: optional back, a single title (never repeated below), optional action. */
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
      {onBack ? <BackButton label={backLabel} onPress={onBack} /> : null}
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
    <Pressable accessibilityLabel={label} accessibilityRole="button" hitSlop={8} onPress={onPress} style={styles.back}>
      <ChevronLeft color={tokens.color.ink} size={22} strokeWidth={1.9} />
    </Pressable>
  );
}
