import { Pressable, Text, View } from "react-native";
import { UserRound, type LucideIcon } from "lucide-react-native";
import { GlassView, isLiquidGlassAvailable } from "expo-glass-effect";

import { featureIcons } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./BottomNavigator.styles";

export type FooterTab = "explore" | "sessions" | "guide" | "plan" | "profile";

type BottomNavigatorProps = { activeTab: FooterTab; onSelect?: (tab: FooterTab) => void };

const tabs: Array<{ id: FooterTab; Icon: LucideIcon; label: string; center?: boolean }> = [
  { id: "explore", Icon: featureIcons.explore, label: "Khám phá" },
  { id: "sessions", Icon: featureIcons.conversations, label: "Hội thoại" },
  { id: "plan", Icon: featureIcons.itinerary, label: "Kế hoạch", center: true },
  { id: "guide", Icon: featureIcons.guide, label: "Cẩm nang" },
  { id: "profile", Icon: UserRound, label: "Hồ sơ" }
];

export function BottomNavigator({ activeTab, onSelect }: BottomNavigatorProps) {
  const nativeGlass = isLiquidGlassAvailable();
  return (
    <View accessibilityRole="tablist" style={[styles.container, nativeGlass && styles.nativeContainer]}>
      {nativeGlass ? <GlassView colorScheme="light" glassEffectStyle="regular" pointerEvents="none" style={styles.glass} /> : null}
      {tabs.map((tab) => {
        const active = tab.id === activeTab;
        if (tab.center) {
          return (
            <Pressable
              accessibilityLabel={tab.label}
              accessibilityRole="tab"
              accessibilityState={{ selected: active }}
              key={tab.id}
              onPress={() => onSelect?.(tab.id)}
              style={({ pressed }) => [styles.tab, styles.centerTab, pressed && styles.tabPressed]}
              testID={`bottom-tab-${tab.id}`}
            >
              <View style={[styles.centerFab, active && styles.centerFabActive]}>
                <tab.Icon
                  color={active ? tokens.color.white : tokens.color.lime}
                  size={24}
                  strokeWidth={2}
                />
              </View>
              <Text numberOfLines={1} style={[styles.label, active && styles.active]}>{tab.label}</Text>
            </Pressable>
          );
        }

        return (
          <Pressable
            accessibilityLabel={tab.label}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            key={tab.id}
            onPress={() => onSelect?.(tab.id)}
            style={({ pressed }) => [styles.tab, pressed && styles.tabPressed]}
            testID={`bottom-tab-${tab.id}`}
          >
            <View style={styles.iconWrap}>
              <tab.Icon
                color={active ? tokens.color.ink : tokens.color.faint}
                size={21}
                strokeWidth={active ? 2.1 : 1.8}
              />
            </View>
            <Text numberOfLines={1} style={[styles.label, active && styles.active]}>{tab.label}</Text>
            <View style={[styles.activeBar, active && styles.activeBarOn]} />
          </Pressable>
        );
      })}
    </View>
  );
}
