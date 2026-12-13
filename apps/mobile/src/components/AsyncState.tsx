import { Text, View } from "react-native";

import { useUiLanguage } from "../config/uiLanguage";
import { materialIcon, type AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { AppButton } from "./AppButton";
import { styles } from "./AsyncState.styles";
import { type IconTone } from "./IconBadge";
export { EmptyState } from "./EmptyState";

const CloudOffIcon = materialIcon("cloud-off");
const RefreshIcon = materialIcon("refresh");

type RetryStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
  /** Icon that says what went wrong; defaults to cloud_off. */
  Icon?: AppIcon;
  tone?: IconTone;
};

type ScreenLoaderProps = { label?: string; Icon?: AppIcon };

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

const retryTileColors: Record<IconTone, { bg: string; fg: string }> = {
  danger: { bg: tokens.color.alertWash, fg: tokens.color.alertRed },
  red: { bg: tokens.color.alertWash, fg: tokens.color.alertRed },
  warning: { bg: tokens.color.cautionWash, fg: tokens.color.cautionAmber },
  clay: { bg: tokens.color.cautionWash, fg: tokens.color.cautionAmber },
  primary: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  green: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen },
  success: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen },
  info: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlueDeep },
  sky: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  lagoon: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  accent: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  lime: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  neutral: { bg: tokens.color.mist, fg: tokens.color.slate },
  ink: { bg: tokens.color.roamBlue, fg: tokens.color.white }
};

/** Error / unavailable / session-expired recovery card matching ST-02 & DESIGN.md. */
export function RetryState({ title, message, actionLabel, onRetry, Icon = CloudOffIcon, tone = "danger" }: RetryStateProps) {
  const { language } = useUiLanguage();
  const action = actionLabel ?? (language === "en" ? "Try again" : "Thử lại");
  const palette = retryTileColors[tone];
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <View style={styles.card}>
        <View importantForAccessibility="no" style={[styles.iconTile, { backgroundColor: palette.bg }]}>
          <Icon color={palette.fg} size={28} strokeWidth={2} />
        </View>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.message}>{message}</Text>
        {action && onRetry ? (
          <AppButton icon={RefreshIcon} label={action} onPress={onRetry} style={styles.action} variant="tonal" />
        ) : null}
      </View>
    </View>
  );
}
