import { useState } from "react";
import { ChevronDown, ChevronRight, ChevronUp, FlaskConical, PlugZap, type LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { IconBadge } from "../../../components/IconBadge";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { demoSurfaces, DEMO_UNAVAILABLE_COPY } from "../demoSurfaces";
import { styles } from "./DemoSurfaceCatalog.styles";

const surfaceIcons: Record<string, LucideIcon> = {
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

/** Compact, collapsible map of which features use the real API and which show labelled demo data. */
export function DemoSurfaceCatalog({ onOpen, openableSurfaces = ["MemoryList", "PrivacyCenter", "TraceSummary"] }: DemoSurfaceCatalogProps) {
  const [expanded, setExpanded] = useState(false);
  const visibleSurfaces = demoSurfaces.filter((item) => item.source !== "hidden");
  const demoCount = visibleSurfaces.filter((item) => item.source === "demo").length;
  const apiCount = visibleSurfaces.length - demoCount;

  return (
    <View style={styles.card} testID="demo-surface-catalog">
      <Pressable accessibilityLabel="Tính năng trong bản demo" accessibilityRole="button" accessibilityState={{ expanded }} onPress={() => setExpanded((current) => !current)} style={styles.header}>
        <IconBadge Icon={featureIcons.ai} size="sm" tone="accent" />
        <View style={styles.headerCopy}>
          <Text style={styles.title}>Tính năng trong bản demo</Text>
          <Text style={styles.summary}>{apiCount} đã kết nối máy chủ · {demoCount} dữ liệu minh hoạ</Text>
        </View>
        {expanded ? <ChevronUp color={tokens.color.muted} size={20} /> : <ChevronDown color={tokens.color.muted} size={20} />}
      </Pressable>
      {expanded ? <View style={styles.list}>
        {visibleSurfaces.map((item) => {
          const isDemo = item.source === "demo";
          const Icon = surfaceIcons[item.surface] ?? featureIcons.ai;
          const canOpen = Boolean(onOpen) && openableSurfaces.includes(item.surface);
          const content = <>
            <Icon color={tokens.color.primary} size={18} />
            <View style={styles.rowCopy}>
              <Text numberOfLines={2} style={styles.rowTitle}>{item.title}</Text>
              <Text numberOfLines={1} style={styles.route}>{item.route}</Text>
            </View>
            <View accessibilityLabel={isDemo ? DEMO_UNAVAILABLE_COPY : item.statusCopy} style={[styles.chip, isDemo ? styles.chipDemo : styles.chipApi]}>
              {isDemo ? <FlaskConical color={tokens.color.accentStrong} size={12} /> : <PlugZap color={tokens.color.success} size={12} />}
              <Text style={[styles.chipText, isDemo ? styles.chipDemoText : styles.chipApiText]}>{isDemo ? "Demo" : "API"}</Text>
            </View>
            {canOpen ? <ChevronRight color={tokens.color.muted} size={16} /> : null}
          </>;
          return canOpen
            ? <Pressable key={item.id} accessibilityLabel={`Mở ${item.title}`} accessibilityRole="button" onPress={() => onOpen?.(item.surface)} style={({ pressed }) => [styles.row, pressed && styles.pressed]}>{content}</Pressable>
            : <View key={item.id} style={styles.row}>{content}</View>;
        })}
      </View> : null}
    </View>
  );
}
