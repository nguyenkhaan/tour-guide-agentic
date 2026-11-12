import type { components } from "../../api/generated/schema";

export type DestinationSummary = components["schemas"]["DestinationSummary"];

export const mockDestinationCatalog: DestinationSummary[] = [
  {
    destination_id: "da-lat",
    name_vi: "Đà Lạt",
    name_en: "Da Lat",
    timezone: "Asia/Ho_Chi_Minh",
    data_version: "demo-1"
  },
  {
    destination_id: "nha-trang",
    name_vi: "Nha Trang",
    name_en: "Nha Trang",
    timezone: "Asia/Ho_Chi_Minh",
    data_version: "demo-1"
  }
];
