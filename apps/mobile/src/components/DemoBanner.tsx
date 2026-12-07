import { FlaskConical } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./DemoBanner.styles";

export const DEMO_COPY = "Dữ liệu minh hoạ, chưa kết nối máy chủ";

type DemoBannerProps = { message?: string; actionLabel?: string; onAction?: () => void; testID?: string };

/** Visible label for demo content; demo data is never shown without it. */
export function DemoBanner({ message = DEMO_COPY, actionLabel, onAction, testID = "demo-banner" }: DemoBannerProps) {
  return (
    <View accessibilityLabel={`Demo. ${message}`} style={styles.banner} testID={testID}>
      <View style={styles.pill}><FlaskConical color={tokens.color.accentStrong} size={13} /><Text style={styles.pillText}>Demo</Text></View>
      <Text numberOfLines={2} style={styles.message}>{message}</Text>
      {actionLabel && onAction ? <Pressable accessibilityRole="button" hitSlop={10} onPress={onAction}><Text style={styles.action}>{actionLabel}</Text></Pressable> : null}
    </View>
  );
}
