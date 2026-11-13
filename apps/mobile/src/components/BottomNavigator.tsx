import { Pressable, Text, View } from "react-native";
import { Map, MessageCircle, Search, UserRound, type LucideIcon } from "lucide-react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./BottomNavigator.styles";

export type FooterTab = "explore" | "sessions" | "plan" | "profile";

type BottomNavigatorProps = { activeTab: FooterTab; onSelect?: (tab: FooterTab) => void };

const tabs: Array<{ id: FooterTab; Icon: LucideIcon; label: string }> = [
  { id: "explore", Icon: Search, label: "Khám phá" },
  { id: "sessions", Icon: MessageCircle, label: "Hội thoại" },
  { id: "plan", Icon: Map, label: "Kế hoạch" },
  { id: "profile", Icon: UserRound, label: "Hồ sơ" }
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
            testID={`bottom-tab-${tab.id}`}
          >
            <tab.Icon color={active ? tokens.color.primary : tokens.color.muted} size={23} strokeWidth={1.8} />
            <Text style={[styles.label, active && styles.active]}>{tab.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
