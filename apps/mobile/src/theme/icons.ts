import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { createElement, type ComponentProps, type ComponentType } from "react";

export type MaterialIconName = ComponentProps<typeof MaterialIcons>["name"];

export type AppIconProps = {
  color?: string;
  size?: number;
  strokeWidth?: number;
};

export type AppIcon = ComponentType<AppIconProps>;

/**
 * Wraps a MaterialIcons glyph in the `{ color, size, strokeWidth }` signature used
 * across shared components so Material icons drop into any icon slot seamlessly.
 */
export function materialIcon(name: MaterialIconName): AppIcon {
  function IconComponent({ color, size = 20 }: AppIconProps) {
    return createElement(MaterialIcons, { color, name, size });
  }
  IconComponent.displayName = `MaterialIcon(${name})`;
  return IconComponent;
}

export function MaterialIcon({
  name,
  color,
  size = 20
}: {
  name: MaterialIconName;
  color?: string;
  size?: number;
}) {
  return createElement(MaterialIcons, { color, name, size });
}

/**
 * Semantic icon vocabulary: every icon is chosen to say the same thing as its label,
 * matching Material Symbols / MaterialIcons in `docs/design/ui-redesign/09-kit.html`.
 */
export const featureIcons = {
  explore: materialIcon("explore"),
  guide: materialIcon("menu-book"),
  assistant: materialIcon("smart-toy"),
  conversations: materialIcon("forum"),
  itinerary: materialIcon("calendar-month"),
  incident: materialIcon("report"),
  alerts: materialIcon("notifications"),
  memory: materialIcon("psychology"),
  privacy: materialIcon("verified-user"),
  location: materialIcon("my-location"),
  trace: materialIcon("timeline"),
  review: materialIcon("fact-check"),
  language: materialIcon("translate"),
  booking: materialIcon("hotel"),
  ai: materialIcon("auto-awesome"),
  budget: materialIcon("account-balance-wallet"),
  time: materialIcon("schedule"),
  place: materialIcon("location-on")
} satisfies Record<string, AppIcon>;

export type PoiCategoryMeta = { label: string; Icon: AppIcon };

const categoryMeta: Record<string, PoiCategoryMeta> = {
  sightseeing: { label: "Tham quan", Icon: materialIcon("landscape") },
  restaurant: { label: "Ăn uống", Icon: materialIcon("restaurant") },
  cafe: { label: "Cà phê", Icon: materialIcon("local-cafe") },
  accommodation: { label: "Lưu trú", Icon: materialIcon("hotel") }
};

export function poiCategoryMeta(category: string | null | undefined): PoiCategoryMeta {
  return (category && categoryMeta[category]) || { label: "Địa điểm", Icon: materialIcon("location-on") };
}

/** Icons for validator/reviewer rule families (see itinerary_validator rule ids). */
export const ruleIcons: Record<string, AppIcon> = {
  opening_hours_unverified: materialIcon("schedule"),
  outside_opening_hours: materialIcon("schedule"),
  weather_hazard_rain: materialIcon("water-drop"),
  weather_hazard_thunderstorm: materialIcon("thunderstorm"),
  restricted_area_active: materialIcon("gpp-maybe"),
  active_restriction: materialIcon("gpp-maybe"),
  age_suitability: materialIcon("gpp-maybe"),
  child_safety: materialIcon("gpp-maybe"),
  elderly_safety: materialIcon("gpp-maybe"),
  restricted_area_unknown: materialIcon("gpp-maybe"),
  invalid_time_window: materialIcon("event-busy"),
  slot_overlap: materialIcon("event-busy"),
  travel_time_unverified: materialIcon("route"),
  insufficient_travel_time: materialIcon("route"),
  walking_distance_unverified: materialIcon("directions-walk"),
  pace_time_exceeded: materialIcon("speed"),
  pace_distance_exceeded: materialIcon("directions-walk"),
  budget_exceeded: materialIcon("account-balance-wallet"),
  budget_incomplete: materialIcon("account-balance-wallet"),
  destination_mismatch: materialIcon("wrong-location"),
  poi_namespace_invalid: materialIcon("wrong-location")
};

export const statusIcons = {
  done: materialIcon("check-circle"),
  unknown: materialIcon("help")
} as const;
