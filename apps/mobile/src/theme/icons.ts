import {
  BedDouble,
  Bell,
  Bot,
  BookOpenText,
  Brain,
  CalendarClock,
  CalendarDays,
  CalendarX,
  CircleCheck,
  CircleHelp,
  Clock,
  CloudLightning,
  CloudRain,
  Coffee,
  Compass,
  Footprints,
  Gauge,
  History,
  Landmark,
  Languages,
  ListChecks,
  LocateFixed,
  MapPin,
  MapPinOff,
  MessagesSquare,
  Route,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Sparkles,
  Ticket,
  UtensilsCrossed,
  Wallet,
  type LucideIcon
} from "lucide-react-native";

/**
 * Semantic icon vocabulary: every icon is chosen to say the same thing as its label,
 * so screens pair a meaning with one icon instead of picking icons ad hoc.
 */
export const featureIcons = {
  explore: Compass,
  guide: BookOpenText,
  assistant: Bot,
  conversations: MessagesSquare,
  itinerary: CalendarDays,
  incident: Siren,
  alerts: Bell,
  memory: Brain,
  privacy: ShieldCheck,
  location: LocateFixed,
  trace: History,
  review: ListChecks,
  language: Languages,
  booking: Ticket,
  ai: Sparkles,
  budget: Wallet,
  time: Clock,
  place: MapPin
} satisfies Record<string, LucideIcon>;

export type PoiCategoryMeta = { label: string; Icon: LucideIcon };

const categoryMeta: Record<string, PoiCategoryMeta> = {
  sightseeing: { label: "Tham quan", Icon: Landmark },
  restaurant: { label: "Ăn uống", Icon: UtensilsCrossed },
  cafe: { label: "Cà phê", Icon: Coffee },
  accommodation: { label: "Lưu trú", Icon: BedDouble }
};

export function poiCategoryMeta(category: string | null | undefined): PoiCategoryMeta {
  return (category && categoryMeta[category]) || { label: "Địa điểm", Icon: MapPin };
}

/** Icons for validator/reviewer rule families (see itinerary_validator rule ids). */
export const ruleIcons: Record<string, LucideIcon> = {
  opening_hours_unverified: Clock,
  outside_opening_hours: Clock,
  weather_hazard_rain: CloudRain,
  weather_hazard_thunderstorm: CloudLightning,
  restricted_area_active: ShieldAlert,
  active_restriction: ShieldAlert,
  age_suitability: ShieldAlert,
  child_safety: ShieldAlert,
  elderly_safety: ShieldAlert,
  restricted_area_unknown: ShieldAlert,
  invalid_time_window: CalendarClock,
  slot_overlap: CalendarX,
  travel_time_unverified: Route,
  insufficient_travel_time: Route,
  walking_distance_unverified: Footprints,
  pace_time_exceeded: Gauge,
  pace_distance_exceeded: Footprints,
  budget_exceeded: Wallet,
  budget_incomplete: Wallet,
  destination_mismatch: MapPinOff,
  poi_namespace_invalid: MapPinOff
};

export const statusIcons = { done: CircleCheck, unknown: CircleHelp } as const;
