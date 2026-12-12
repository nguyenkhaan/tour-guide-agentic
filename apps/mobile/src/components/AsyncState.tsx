import { CloudOff, RefreshCw, type LucideIcon } from "lucide-react-native";
import { Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { AppButton } from "./AppButton";
import { type IconTone } from "./IconBadge";
export { EmptyState } from "./EmptyState";
import { styles } from "./AsyncState.styles";
import { useUiLanguage } from "../config/uiLanguage";

type RetryStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
  /** Icon that says what went wrong; defaults to a "no connection" cloud. */
  Icon?: LucideIcon;
  tone?: IconTone;
};

type ScreenLoaderProps = { label?: string; Icon?: LucideIcon };

export function ScreenLoader({ label, Icon: _Icon }: ScreenLoaderProps) {
  const { language } = useUiLanguage();
  return (
    <View accessibilityLabel="loading" style={styles.loaderContainer}>
      <View style={styles.skelTopRow}>
        <View style={[styles.skelPill, styles.skelPillWide]} />
        <View style={[styles.skelPill, styles.skelPillShort]} />
      </View>
      <View style={styles.skelTitleWrap}>
        <View style={[styles.skelBar, styles.skelBarLg]} />
        <View style={[styles.skelBar, styles.skelBarMd]} />
      </View>
      <View style={styles.skelCard} />
      <View style={[styles.skelBar, styles.skelBarSm]} />
      <View style={styles.skelLargeCard} />
      <View style={styles.loaderFooter}>
        <Text style={styles.loaderCaption}>{label ?? (language === "en" ? "Loading…" : "Đang tải…")}</Text>
      </View>
    </View>
  );
}

const retryCircleColors: Record<IconTone, { bg: string; fg: string }> = {
  danger: { bg: tokens.color.redSoft, fg: tokens.color.red },
  red: { bg: tokens.color.redSoft, fg: tokens.color.red },
  warning: { bg: tokens.color.claySoft, fg: tokens.color.clay },
  clay: { bg: tokens.color.claySoft, fg: tokens.color.clay },
  primary: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  green: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  success: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  info: { bg: tokens.color.skySoft, fg: tokens.color.sky },
  sky: { bg: tokens.color.skySoft, fg: tokens.color.sky },
  accent: { bg: tokens.color.limeSoft, fg: tokens.color.limeInk },
  lime: { bg: tokens.color.limeSoft, fg: tokens.color.limeInk },
  neutral: { bg: tokens.color.sunk, fg: tokens.color.muted },
  ink: { bg: tokens.color.ink, fg: tokens.color.lime }
};

export function RetryState({ title, message, actionLabel, onRetry, Icon = CloudOff, tone = "danger" }: RetryStateProps) {
  const { language } = useUiLanguage();
  const action = actionLabel ?? (language === "en" ? "Try again" : "Thử lại");
  const palette = retryCircleColors[tone];
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <View importantForAccessibility="no" style={[styles.heroCircle, { backgroundColor: palette.bg }]}>
        <Icon color={palette.fg} size={44} strokeWidth={1.9} />
      </View>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
      {action && onRetry ? (
        <AppButton icon={RefreshCw} label={action} onPress={onRetry} style={styles.action} variant="primary" />
      ) : null}
    </View>
  );
}
