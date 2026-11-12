import { Pressable, StyleSheet, Text, View } from "react-native";

import { tokens } from "../theme/tokens";

export type FooterTab = "explore" | "saved" | "plan" | "profile";

type BottomNavigatorProps = { activeTab: FooterTab; onSelect?: (tab: FooterTab) => void };

const tabs: Array<{ id: FooterTab; icon: string; label: string }> = [
  { id: "explore", icon: "⌕", label: "Khám phá" },
  { id: "saved", icon: "♡", label: "Đã lưu" },
  { id: "plan", icon: "⌘", label: "Kế hoạch" },
  { id: "profile", icon: "◯", label: "Hồ sơ" }
];

export function BottomNavigator({ activeTab, onSelect }: BottomNavigatorProps) {
  return (
    <View accessibilityRole="tablist" style={styles.container}>
      {tabs.map((tab) => {
        const active = tab.id === activeTab;
        return (
          <Pressable
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            key={tab.id}
            onPress={() => onSelect?.(tab.id)}
            style={styles.tab}
          >
            <Text style={[styles.icon, active && styles.active]}>{tab.icon}</Text>
            <Text style={[styles.label, active && styles.active]}>{tab.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  active: { color: tokens.color.primary },
  container: { backgroundColor: tokens.color.white, borderTopColor: tokens.color.border, borderTopWidth: StyleSheet.hairlineWidth, flexDirection: "row", minHeight: tokens.size.footer },
  icon: { color: tokens.color.muted, fontSize: 25, lineHeight: 29 },
  label: { color: tokens.color.muted, fontSize: 11, fontWeight: "600" },
  tab: { alignItems: "center", flex: 1, gap: tokens.spacing.xxs, justifyContent: "center" }
});
