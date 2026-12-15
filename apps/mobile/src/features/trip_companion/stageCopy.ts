import type { CompanionStage } from "../../api/client/tourGuideApi";

type Language = "vi" | "en";

const COPY: Record<CompanionStage, Record<Language, string>> = {
  preparing_preview: { vi: "Đang chuẩn bị bản xem trước…", en: "Preparing itinerary preview…" },
  retrieving_knowledge: { vi: "Đang tra cứu nguồn cho {label}…", en: "Checking sources for {label}…" },
  queued: { vi: "Đang bắt đầu…", en: "Starting…" },
  compacting: { vi: "Đang nén ngữ cảnh…", en: "Compacting context…" },
  reading_trip: { vi: "Đang xem lịch trình…", en: "Reading your itinerary…" },
  checking_weather: { vi: "Đang xem thời tiết…", en: "Checking the weather…" },
  checking_route: { vi: "Đang tính đường đi…", en: "Checking the route…" },
  looking_up_place: { vi: "Đang tra cứu {label}…", en: "Looking up {label}…" },
  searching_places: { vi: "Đang tìm địa điểm phù hợp…", en: "Searching places…" },
  writing: { vi: "Đang soạn câu trả lời…", en: "Writing the answer…" }
};

const FALLBACK_LABEL: Record<Language, string> = { vi: "địa điểm", en: "the place" };

/** Status copy for one agent step; the server only sends the enum and a catalog POI name. */
export function stageCopy(stage: CompanionStage, label: string | null | undefined, language: Language): string {
  return COPY[stage][language].replace("{label}", label || FALLBACK_LABEL[language]);
}

export function thinkingSummary(durationMs: number | undefined, language: Language): string {
  const seconds = Math.max(1, Math.round((durationMs ?? 0) / 1000));
  return language === "en" ? `Thought for ${seconds} s` : `Đã suy nghĩ ${seconds} giây`;
}

export const RECONNECTING_COPY: Record<Language, string> = {
  vi: "Mất kết nối, đang thử lại…",
  en: "Connection lost, retrying…"
};
