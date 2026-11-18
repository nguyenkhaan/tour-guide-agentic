/**
 * Demo fixture for the memory screen (UC-07). There is no mobile memory contract yet, so these
 * types are deliberately separate from the generated API types and nothing here is sent to the backend.
 * No personal data, no coordinates. Expiry follows D-08: normal memory 90 days, sensitive memory 30 days.
 */
export type DemoMemoryKind = "diet" | "pace" | "health" | "place" | "budget" | "other";
export type DemoMemorySource = "conversation" | "user";
export type DemoMemoryScope = { kind: "all" } | { kind: "destination"; destinationId: string; destinationName: string };

export type DemoMemoryItem = {
  id: string;
  kind: DemoMemoryKind;
  text: string;
  scope: DemoMemoryScope;
  source: DemoMemorySource;
  sensitive: boolean;
  /** ISO date (yyyy-mm-dd). */
  expiresOn: string;
};

export type DemoMemorySuggestion = { id: string; kind: DemoMemoryKind; text: string; quote: string };

export const DEMO_DESTINATIONS = [
  { destinationId: "da-lat", destinationName: "Đà Lạt" },
  { destinationId: "nha-trang", destinationName: "Nha Trang" }
] as const;

export const MEMORY_RETENTION_DAYS = { normal: 90, sensitive: 30 } as const;

export const demoMemoryItems: DemoMemoryItem[] = [
  { id: "mem-1", kind: "diet", text: "Cả nhóm ăn chay", scope: { kind: "all" }, source: "conversation", sensitive: false, expiresOn: "2027-02-10" },
  { id: "mem-2", kind: "pace", text: "Thích đi thong thả, tối đa 4 điểm mỗi ngày", scope: { kind: "all" }, source: "user", sensitive: false, expiresOn: "2027-01-28" },
  { id: "mem-3", kind: "health", text: "Hạn chế leo dốc và đi bộ đường dài", scope: { kind: "all" }, source: "user", sensitive: true, expiresOn: "2026-12-12" },
  { id: "mem-4", kind: "place", text: "Đã ghé Hồ Xuân Hương", scope: { kind: "destination", destinationId: "da-lat", destinationName: "Đà Lạt" }, source: "conversation", sensitive: false, expiresOn: "2027-02-05" },
  { id: "mem-5", kind: "other", text: "Ưu tiên tham quan trong nhà khi trời mưa", scope: { kind: "destination", destinationId: "da-lat", destinationName: "Đà Lạt" }, source: "user", sensitive: false, expiresOn: "2027-01-15" },
  { id: "mem-6", kind: "pace", text: "Muốn ra biển vào buổi sáng sớm", scope: { kind: "destination", destinationId: "nha-trang", destinationName: "Nha Trang" }, source: "conversation", sensitive: false, expiresOn: "2027-02-01" }
];

export const demoMemorySuggestion: DemoMemorySuggestion = {
  id: "suggest-1",
  kind: "diet",
  text: "Thích món địa phương, không quá cay",
  quote: "Nhà mình thích ăn món địa phương nhưng đừng cay quá nhé"
};
