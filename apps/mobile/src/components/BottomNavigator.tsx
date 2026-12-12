import { Pressable, Text, View } from "react-native";
import { Book, Compass, Map, MessageSquare, User, type LucideIcon } from "lucide-react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./BottomNavigator.styles";
import { useUiLanguage } from "../config/uiLanguage";

export type FooterTab = "explore" | "sessions" | "guide" | "plan" | "profile";

type BottomNavigatorProps = { activeTab: FooterTab; onSelect?: (tab: FooterTab) => void };

const tabs: Array<{ id: FooterTab; Icon: LucideIcon; label: string; center?: boolean }> = [
  { id: "explore", Icon: Compass, label: "Khám phá" },
  { id: "sessions", Icon: MessageSquare, label: "Hội thoại" },
  { id: "plan", Icon: Map, label: "Kế hoạch", center: true },
  { id: "guide", Icon: Book, label: "Cẩm nang" },
  { id: "profile", Icon: User, label: "Hồ sơ" }
];

/** Floating tab bar (`.navB`): white bar with a center notch and the raised ink planning button. */
export function BottomNavigator({ activeTab, onSelect }: BottomNavigatorProps) {
  const { language } = useUiLanguage();
  const english: Record<FooterTab, string> = { explore: "Explore", sessions: "Chats", plan: "Plans", guide: "Guide", profile: "Profile" };
  const center = tabs.find((tab) => tab.center);
  const centerActive = center?.id === activeTab;
  return (
    <View style={styles.wrap}>
      <View pointerEvents="none" style={styles.bar} />
      <View pointerEvents="none" style={styles.notch} />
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
              {tab.center ? null : <tab.Icon color={active ? tokens.color.ink : tokens.color.faint} size={22} strokeWidth={1.9} />}
              <Text numberOfLines={1} style={[styles.label, active && styles.active]}>{label}</Text>
              <View style={[styles.activeBar, active && styles.activeBarOn]} />
            </Pressable>
          );
        })}
      </View>
      {center ? (
        <Pressable
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          onPress={() => onSelect?.(center.id)}
          style={[styles.centerFab, centerActive && styles.centerFabActive]}
        >
          <center.Icon color={centerActive ? tokens.color.white : tokens.color.lime} size={26} strokeWidth={1.9} />
        </Pressable>
      ) : null}
    </View>
  );
}
