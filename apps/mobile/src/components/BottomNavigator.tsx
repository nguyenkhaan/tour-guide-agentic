import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Pressable, Text, View } from "react-native";

import { useUiLanguage } from "../config/uiLanguage";
import type { MaterialIconName } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./BottomNavigator.styles";

export type FooterTab = "explore" | "sessions" | "guide" | "plan" | "profile";

type BottomNavigatorProps = { activeTab: FooterTab; onSelect?: (tab: FooterTab) => void };

const tabs: Array<{ id: FooterTab; icon: MaterialIconName; label: string; center?: boolean }> = [
  { id: "explore", icon: "explore", label: "Khám phá" },
  { id: "sessions", icon: "forum", label: "Hội thoại" },
  { id: "plan", icon: "add", label: "Kế hoạch", center: true },
  { id: "guide", icon: "menu-book", label: "Cẩm nang" },
  { id: "profile", icon: "person", label: "Hồ sơ" }
];

/** Floating tab bar (`.bnav` in 09-kit.html): 72px white pill (r=40), blue active circle, raised center FAB. */
export function BottomNavigator({ activeTab, onSelect }: BottomNavigatorProps) {
  const { language } = useUiLanguage();
  const english: Record<FooterTab, string> = {
    explore: "Explore",
    sessions: "Chats",
    plan: "Plans",
    guide: "Guide",
    profile: "Profile"
  };
  const center = tabs.find((tab) => tab.center);
  const centerActive = center?.id === activeTab;
  return (
    <View style={styles.wrap}>
      <View pointerEvents="none" style={styles.bar} />
      <View accessibilityRole="tablist" style={styles.items}>
        {tabs.map((tab) => {
          const active = tab.id === activeTab;
          const label = language === "en" ? english[tab.id] : tab.label;
          return (
            <Pressable
              accessibilityLabel={label}
              accessibilityRole="tab"
              accessibilityState={{ selected: active }}
              key={tab.id}
              onPress={() => onSelect?.(tab.id)}
              style={({ pressed }) => [styles.tab, tab.center && styles.centerTab, pressed && styles.tabPressed]}
              testID={`bottom-tab-${tab.id}`}
            >
              {tab.center ? null : (
                <View style={[styles.iconWrap, active && styles.iconWrapActive]}>
                  <MaterialIcons
                    color={active ? tokens.color.white : tokens.color.slateMuted}
                    name={tab.icon}
                    size={23}
                  />
                </View>
              )}
              <Text numberOfLines={1} style={[styles.label, active && styles.active]}>
                {label}
              </Text>
            </Pressable>
          );
        })}
      </View>
      {center ? (
        <Pressable
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          onPress={() => onSelect?.(center.id)}
          style={({ pressed }) => [
            styles.centerFab,
            centerActive ? styles.centerFabActive : styles.centerFabGradient,
            pressed && styles.centerFabPressed
          ]}
        >
          <MaterialIcons
            color={tokens.color.white}
            name={centerActive ? "map" : "add"}
            size={24}
          />
        </Pressable>
      ) : null}
    </View>
  );
}
