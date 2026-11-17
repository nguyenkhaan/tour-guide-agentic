import { Pressable, Text, View } from "react-native";
import { UserRound, type LucideIcon } from "lucide-react-native";

import { featureIcons } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./BottomNavigator.styles";

export type FooterTab = "explore" | "sessions" | "guide" | "plan" | "profile";

type BottomNavigatorProps = { activeTab: FooterTab; onSelect?: (tab: FooterTab) => void };

const tabs: Array<{ id: FooterTab; Icon: LucideIcon; label: string }> = [
  { id: "explore", Icon: featureIcons.explore, label: "Khám phá" },
  { id: "sessions", Icon: featureIcons.conversations, label: "Hội thoại" },
  { id: "guide", Icon: featureIcons.guide, label: "Cẩm nang" },
  { id: "plan", Icon: featureIcons.itinerary, label: "Kế hoạch" },
  { id: "profile", Icon: UserRound, label: "Hồ sơ" }
];

export function BottomNavigator({ activeTab, onSelect }: BottomNavigatorProps) {
  return (
    <View accessibilityRole="tablist" style={styles.container}>
      {tabs.map((tab) => {
        const active = tab.id === activeTab;
        const center = tab.id === "guide";
        return (
          <Pressable
            accessibilityLabel={tab.label}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            key={tab.id}
            onPress={() => onSelect?.(tab.id)}
            style={styles.tab}
            testID={`bottom-tab-${tab.id}`}
          >
            <View style={[styles.iconWrap, active && styles.iconWrapActive, center && styles.centerWrap, center && active && styles.centerWrapActive]}>
              <tab.Icon color={center ? (active ? tokens.color.white : tokens.color.primary) : active ? tokens.color.primary : tokens.color.muted} size={center ? 24 : 22} strokeWidth={active ? 2.3 : 1.9} />
            </View>
            <Text numberOfLines={1} style={[styles.label, active && styles.active]}>{tab.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
