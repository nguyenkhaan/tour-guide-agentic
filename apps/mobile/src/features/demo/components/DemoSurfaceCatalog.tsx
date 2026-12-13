import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";

import { featureIcons, type AppIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { SettingsBadge, SettingsRow } from "../../profile/components/SettingsRow";
import { demoSurfaces, DEMO_UNAVAILABLE_COPY } from "../demoSurfaces";
import { styles } from "./DemoSurfaceCatalog.styles";

const surfaceIcons: Record<string, AppIcon> = {
  TripAssistant: featureIcons.assistant,
  GuideDetail: featureIcons.guide,
  PrivacyCenter: featureIcons.privacy,
  IncidentReport: featureIcons.incident,
  ItineraryResult: featureIcons.itinerary,
  ReviewSummary: featureIcons.review,
  TripAlertRow: featureIcons.alerts,
  TraceSummary: featureIcons.trace,
  MemoryList: featureIcons.memory
};

type DemoSurfaceCatalogProps = {
  /** Called for rows whose surface the host can open directly; rows without a handler stay informational. */
  onOpen?: (surface: string) => void;
  openableSurfaces?: readonly string[];
};

/**
 * "Tính năng đang thử" row (PRO-01) inside the Profile "Bảo mật & minh bạch" group: keeps the Demo label (D-25)
 * and expands to show which features use the real API and which show labelled demo data.
 */
export function DemoSurfaceCatalog({ onOpen, openableSurfaces = ["MemoryList", "PrivacyCenter", "TraceSummary"] }: DemoSurfaceCatalogProps) {
  const [expanded, setExpanded] = useState(false);
  const visibleSurfaces = demoSurfaces.filter((item) => item.source !== "hidden");
  const demoCount = visibleSurfaces.filter((item) => item.source === "demo").length;
  const apiCount = visibleSurfaces.length - demoCount;

  return (
    <View testID="demo-surface-catalog">
      <SettingsRow
        accessibilityLabel="Tính năng đang thử"
        accessibilityState={{ expanded }}
        badge={<SettingsBadge label="Demo" tone="warn" />}
        caption={`${apiCount} đã kết nối máy chủ · ${demoCount} dữ liệu minh hoạ`}
        icon="science"
        label="Tính năng đang thử"
        onPress={() => setExpanded((current) => !current)}
        right={<MaterialIcons color={tokens.color.slateFaint} name={expanded ? "expand-less" : "expand-more"} size={22} />}
        tone="mist"
      />
      {expanded ? <View style={styles.list}>
        {visibleSurfaces.map((item) => {
          const isDemo = item.source === "demo";
          const Icon = surfaceIcons[item.surface] ?? featureIcons.ai;
          const canOpen = Boolean(onOpen) && openableSurfaces.includes(item.surface);
          const content = <>
            <Icon color={tokens.color.slate} size={18} />
            <View style={styles.rowCopy}>
              <Text numberOfLines={2} style={styles.rowTitle}>{item.title}</Text>
              <Text numberOfLines={1} style={styles.route}>{item.route}</Text>
            </View>
            <View accessibilityLabel={isDemo ? DEMO_UNAVAILABLE_COPY : item.statusCopy} style={[styles.chip, isDemo ? styles.chipDemo : styles.chipApi]}>
              <MaterialIcons color={isDemo ? tokens.color.cautionAmber : tokens.color.verifiedGreen} name={isDemo ? "science" : "power"} size={12} />
              <Text style={[styles.chipText, isDemo ? styles.chipDemoText : styles.chipApiText]}>{isDemo ? "Demo" : "API"}</Text>
            </View>
            {canOpen ? <MaterialIcons color={tokens.color.slateFaint} name="chevron-right" size={18} /> : null}
          </>;
          return canOpen
            ? <Pressable key={item.id} accessibilityLabel={`Mở ${item.title}`} accessibilityRole="button" onPress={() => onOpen?.(item.surface)} style={({ pressed }) => [styles.row, pressed && styles.pressed]}>{content}</Pressable>
            : <View key={item.id} style={styles.row}>{content}</View>;
        })}
      </View> : null}
    </View>
  );
}
