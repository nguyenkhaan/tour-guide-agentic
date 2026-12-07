// Auto-generated from data/destinations/ da-lat & nha-trang manifests and pois.yaml
// Do not edit manually. Zero "any".

import type { components } from "../../../api/generated/schema";

export type PoiImageStatus = "verified" | "unverified" | "unavailable";

export type CatalogPoi = {
  poi_id: string;
  destination_id: string;
  name_vi: string;
  name_en: string;
  category: string;
  lat: number;
  lon: number;
  opening_hours: string | null;
  opening_hours_status: "verified" | "unverified";
  reception_hours?: string | null;
  ticket_price_vnd: number | null;
  price_status: "verified" | "unverified";
  avg_visit_minutes: number | null;
  tags: string[];
  source_url: string;
  license: string;
  verified_at: string;
  highlight_note?: string;
  best_time_to_visit?: string;
  imageUrl?: string | null;
  imageStatus?: PoiImageStatus;
  imageSourceUrl?: string | null;
  imageLicense?: string | null;
  ticket_prices?: components["schemas"]["DestinationTicketPriceRule"][];
  price_range_vnd?: components["schemas"]["DestinationPriceRange"] | null;
  ticket_price_range_vnd?: components["schemas"]["DestinationPriceRange"] | null;
};

export type DestinationBounds = {
  north: number;
  south: number;
  east: number;
  west: number;
};

export type GeographyHint = "highland_lake" | "coastal_bay" | "generic";

export const DESTINATION_BOUNDS: Record<string, DestinationBounds> = {
  "da-lat": {
    "north": 12.1,
    "south": 11.65,
    "east": 108.55,
    "west": 108.2
  },
  "nha-trang": {
    "north": 12.65,
    "south": 12.0,
    "east": 109.35,
    "west": 109.1
  }
};

export const GEOGRAPHY_HINTS: Record<string, GeographyHint> = {
  "da-lat": "highland_lake",
  "nha-trang": "coastal_bay"
};

export const POI_CATALOG: Record<string, CatalogPoi> = {
  "da-lat:poi:001": {
    "poi_id": "da-lat:poi:001",
    "destination_id": "da-lat",
    "name_vi": "Thác Datanla",
    "name_en": "Datanla Waterfall",
    "category": "sightseeing",
    "lat": 11.9028,
    "lon": 108.4489,
    "opening_hours": "Mo-Su 07:30-17:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 120000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "waterfall",
      "adventure"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Trải nghiệm máng trượt xuyên rừng thông dài nhất Đông Nam Á.",
    "best_time_to_visit": "08:00 - 11:00 (nắng đẹp, không trơn trượt)"
  },
  "da-lat:poi:002": {
    "poi_id": "da-lat:poi:002",
    "destination_id": "da-lat",
    "name_vi": "Ga Đà Lạt",
    "name_en": "Da Lat Railway Station",
    "category": "sightseeing",
    "lat": 11.9417,
    "lon": 108.4549,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "history",
      "photography",
      "architecture"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Nhà ga xe lửa cổ kính nhất Đông Dương với kiến trúc Art Deco.",
    "best_time_to_visit": "08:30 - 10:30"
  },
  "da-lat:poi:003": {
    "poi_id": "da-lat:poi:003",
    "destination_id": "da-lat",
    "name_vi": "Dinh III Bảo Đại",
    "name_en": "Bao Dai Summer Palace",
    "category": "sightseeing",
    "lat": 11.9304,
    "lon": 108.4294,
    "opening_hours": "Mo-Su 07:00-17:30",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 30000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "history",
      "culture",
      "palace"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Dinh_III",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Biệt điện mùa hè của vị hoàng đế cuối cùng triều Nguyễn.",
    "best_time_to_visit": "09:00 - 11:30"
  },
  "da-lat:poi:004": {
    "poi_id": "da-lat:poi:004",
    "destination_id": "da-lat",
    "name_vi": "Hồ Tuyền Lâm",
    "name_en": "Tuyen Lam Lake",
    "category": "sightseeing",
    "lat": 11.89,
    "lon": 108.425,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "lake",
      "relaxing"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%E1%BB%93_Tuy%E1%BB%81n_L%C3%A2m",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Hồ nước ngọt lớn nhất Đà Lạt, bao quanh bởi rừng thông nguyên sinh.",
    "best_time_to_visit": "15:00 - 17:00 (hoàng hôn mặt hồ)"
  },
  "da-lat:poi:005": {
    "poi_id": "da-lat:poi:005",
    "destination_id": "da-lat",
    "name_vi": "Hồ Than Thở",
    "name_en": "Lake of Sighs",
    "category": "sightseeing",
    "lat": 11.9542,
    "lon": 108.4731,
    "opening_hours": "Mo-Su 08:00-17:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 20000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "lake",
      "romance"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%E1%BB%93_Than_Th%E1%BB%9F",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, lake, romance."
  },
  "da-lat:poi:006": {
    "poi_id": "da-lat:poi:006",
    "destination_id": "da-lat",
    "name_vi": "Chùa Linh Phước",
    "name_en": "Linh Phuoc Pagoda",
    "category": "sightseeing",
    "lat": 11.9442,
    "lon": 108.4986,
    "opening_hours": "Mo-Su 07:00-17:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "religion",
      "architecture",
      "pagoda"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Ch%C3%B9a_Linh_Ph%C6%B0%E1%BB%9Bc",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, religion, architecture, pagoda."
  },
  "da-lat:poi:007": {
    "poi_id": "da-lat:poi:007",
    "destination_id": "da-lat",
    "name_vi": "Biệt thự Hằng Nga — Crazy House",
    "name_en": "Crazy House",
    "category": "sightseeing",
    "lat": 11.935,
    "lon": 108.4308,
    "opening_hours": "Mo-Su 08:30-18:30",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 80000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "architecture",
      "photography",
      "art"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Bi%E1%BB%87t_th%E1%BB%B1_H%E1%BA%B1ng_Nga",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Kiến trúc siêu thực được báo giới quốc tế bình chọn vào top kỳ lạ nhất thế giới.",
    "best_time_to_visit": "14:00 - 16:00"
  },
  "da-lat:poi:008": {
    "poi_id": "da-lat:poi:008",
    "destination_id": "da-lat",
    "name_vi": "Chợ Đà Lạt",
    "name_en": "Da Lat Market",
    "category": "sightseeing",
    "lat": 11.9425,
    "lon": 108.4372,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "market",
      "street_food",
      "shopping"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Ch%E1%BB%A3_%C4%90%C3%A0_L%E1%BA%A1t",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Khu chợ sầm uất với đặc sản bánh tráng nướng, sữa đậu nành nóng.",
    "best_time_to_visit": "18:30 - 21:00"
  },
  "da-lat:poi:009": {
    "poi_id": "da-lat:poi:009",
    "destination_id": "da-lat",
    "name_vi": "Hồ Xuân Hương",
    "name_en": "Xuan Huong Lake",
    "category": "sightseeing",
    "lat": 11.9411,
    "lon": 108.4442,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "lake",
      "walking"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%E1%BB%93_Xu%C3%A2n_H%C6%B0%C6%A1ng_%28%C4%90%C3%A0_L%E1%BA%A1t%29",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Trái tim của thành phố sương mù, lý tưởng để đạp vịt và đi dạo bình minh.",
    "best_time_to_visit": "06:30 - 08:00 hoặc 16:30 - 18:00"
  },
  "da-lat:poi:010": {
    "poi_id": "da-lat:poi:010",
    "destination_id": "da-lat",
    "name_vi": "Chùa Linh Sơn",
    "name_en": "Linh Son Pagoda",
    "category": "sightseeing",
    "lat": 11.9469,
    "lon": 108.4358,
    "opening_hours": "Mo-Su 06:00-20:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "religion",
      "temple"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Ch%C3%B9a_Linh_S%C6%A1n_%28%C4%90%C3%A0_L%E1%BA%A1t%29",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, religion, temple."
  },
  "da-lat:poi:011": {
    "poi_id": "da-lat:poi:011",
    "destination_id": "da-lat",
    "name_vi": "Núi Langbiang",
    "name_en": "Langbiang Mountain",
    "category": "sightseeing",
    "lat": 12.0461,
    "lon": 108.4389,
    "opening_hours": "Mo-Su 07:30-17:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "mountain",
      "trekking"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/N%C3%BAi_Langbiang",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, mountain, trekking."
  },
  "da-lat:poi:012": {
    "poi_id": "da-lat:poi:012",
    "destination_id": "da-lat",
    "name_vi": "Thung lũng Tình Yêu",
    "name_en": "Valley of Love",
    "category": "sightseeing",
    "lat": 11.9778,
    "lon": 108.4503,
    "opening_hours": "Mo-Su 07:30-22:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 260069,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "romantic",
      "park"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Thung_l%C5%A9ng_T%C3%ACnh_Y%C3%AAu",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Khu du lịch sinh thái lãng mạn với cầu kính 7D và đồi hoa rực rỡ.",
    "best_time_to_visit": "08:00 - 11:00"
  },
  "da-lat:poi:013": {
    "poi_id": "da-lat:poi:013",
    "destination_id": "da-lat",
    "name_vi": "Dinh I",
    "name_en": "King Palace Dinh I",
    "category": "sightseeing",
    "lat": 11.9286,
    "lon": 108.4686,
    "opening_hours": "Mo-Su 07:00-17:30",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 50000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "history",
      "culture",
      "architecture"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Dinh_I",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng history, culture, architecture."
  },
  "da-lat:poi:014": {
    "poi_id": "da-lat:poi:014",
    "destination_id": "da-lat",
    "name_vi": "Dinh II",
    "name_en": "Dinh II Palace",
    "category": "sightseeing",
    "lat": 11.9389,
    "lon": 108.4486,
    "opening_hours": "Mo-Su 07:00-17:30",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 40000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "history",
      "architecture"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Dinh_II",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng history, architecture."
  },
  "da-lat:poi:015": {
    "poi_id": "da-lat:poi:015",
    "destination_id": "da-lat",
    "name_vi": "Nhà thờ chính tòa Đà Lạt — Nhà thờ Con Gà",
    "name_en": "Da Lat Cathedral",
    "category": "sightseeing",
    "lat": 11.9367,
    "lon": 108.4375,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "church",
      "architecture"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Nh%C3%A0_th%E1%BB%9D_ch%C3%ADnh_t%C3%B2a_%C4%90%C3%A0_L%E1%BA%A1t",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, church, architecture."
  },
  "da-lat:poi:016": {
    "poi_id": "da-lat:poi:016",
    "destination_id": "da-lat",
    "name_vi": "Thác Cam Ly",
    "name_en": "Cam Ly Waterfall",
    "category": "sightseeing",
    "lat": 11.9422,
    "lon": 108.4194,
    "opening_hours": "Mo-Su 07:00-17:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 40000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "waterfall"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Th%C3%A1c_Cam_Ly",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, waterfall."
  },
  "da-lat:poi:017": {
    "poi_id": "da-lat:poi:017",
    "destination_id": "da-lat",
    "name_vi": "Thác Prenn",
    "name_en": "Prenn Waterfall",
    "category": "sightseeing",
    "lat": 11.8767,
    "lon": 108.4678,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "waterfall"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Th%C3%A1c_Prenn",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, waterfall."
  },
  "da-lat:poi:018": {
    "poi_id": "da-lat:poi:018",
    "destination_id": "da-lat",
    "name_vi": "Thác Pongour",
    "name_en": "Pongour Waterfall",
    "category": "sightseeing",
    "lat": 11.6908,
    "lon": 108.2611,
    "opening_hours": "Mo-Su 07:00-17:30",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 20000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "waterfall",
      "landscape"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Th%C3%A1c_Pongour",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, waterfall, landscape."
  },
  "da-lat:poi:019": {
    "poi_id": "da-lat:poi:019",
    "destination_id": "da-lat",
    "name_vi": "Làng Cù Lần",
    "name_en": "Cu Lan Village",
    "category": "sightseeing",
    "lat": 12.0139,
    "lon": 108.3283,
    "opening_hours": "Mo-Su 08:00-17:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 120000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "village",
      "nature"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/L%C3%A0ng_C%C3%B9_L%E1%BA%A7n",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, village, nature."
  },
  "da-lat:poi:020": {
    "poi_id": "da-lat:poi:020",
    "destination_id": "da-lat",
    "name_vi": "Samten Hills Dalat",
    "name_en": "Samten Hills Dalat",
    "category": "sightseeing",
    "lat": 11.6929,
    "lon": 108.4239,
    "opening_hours": "Mo-Su 06:00-20:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 248876,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "religion",
      "landscape"
    ],
    "source_url": "https://mapcarta.com/N13601118101",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, religion, landscape."
  },
  "da-lat:poi:021": {
    "poi_id": "da-lat:poi:021",
    "destination_id": "da-lat",
    "name_vi": "Curry Chaaa",
    "name_en": "Curry Chaaa Restaurant",
    "category": "restaurant",
    "lat": 11.9439,
    "lon": 108.435,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "indian_food",
      "dinner"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Da_Lat#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Quán cà ri Nhật ấm cúng phù hợp tiết trời se lạnh.",
    "best_time_to_visit": "11:30 - 13:00"
  },
  "da-lat:poi:022": {
    "poi_id": "da-lat:poi:022",
    "destination_id": "da-lat",
    "name_vi": "Bánh ướt lòng gà LONG",
    "name_en": "Long Chicken Wet Cake",
    "category": "restaurant",
    "lat": 11.9472,
    "lon": 108.4394,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "local_food",
      "street_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Da_Lat#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Món ăn đặc sản nức tiếng Đà Lạt với lòng gà dai giòn và nước mắm chua ngọt.",
    "best_time_to_visit": "07:00 - 10:00"
  },
  "da-lat:poi:023": {
    "poi_id": "da-lat:poi:023",
    "destination_id": "da-lat",
    "name_vi": "Cơm chay Thanh Đạm",
    "name_en": "Thanh Dam Vegetarian",
    "category": "restaurant",
    "lat": 11.9458,
    "lon": 108.4339,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "vegetarian",
      "local_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Da_Lat#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, vegetarian, local_food."
  },
  "da-lat:poi:024": {
    "poi_id": "da-lat:poi:024",
    "destination_id": "da-lat",
    "name_vi": "Vcafe",
    "name_en": "Vcafe Dalat",
    "category": "restaurant",
    "lat": 11.9419,
    "lon": 108.4353,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "cafe",
      "western_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Da_Lat#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, cafe, western_food."
  },
  "da-lat:poi:025": {
    "poi_id": "da-lat:poi:025",
    "destination_id": "da-lat",
    "name_vi": "IndiaGate",
    "name_en": "IndiaGate Restaurant",
    "category": "restaurant",
    "lat": 11.9392,
    "lon": 108.4414,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "indian_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Da_Lat#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, indian_food."
  },
  "da-lat:poi:026": {
    "poi_id": "da-lat:poi:026",
    "destination_id": "da-lat",
    "name_vi": "Ana Mandara Villas",
    "name_en": "Ana Mandara Villas Dalat",
    "category": "accommodation",
    "lat": 11.9467,
    "lon": 108.4239,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "villa"
    ],
    "source_url": "https://anamandara-resort.com/vi/resort-policy/",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-11-20",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, resort, villa.",
    "reception_hours": "24/7"
  },
  "da-lat:poi:027": {
    "poi_id": "da-lat:poi:027",
    "destination_id": "da-lat",
    "name_vi": "Dalat Du Parc Heritage Boutique Hotel",
    "name_en": "Dalat Du Parc Hotel",
    "category": "accommodation",
    "lat": 11.9361,
    "lon": 108.4367,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "heritage"
    ],
    "source_url": "https://www.agoda.com/du-parc-hotel-dalat/hotel/dalat-vn.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel, heritage.",
    "reception_hours": "24/7"
  },
  "da-lat:poi:028": {
    "poi_id": "da-lat:poi:028",
    "destination_id": "da-lat",
    "name_vi": "Dalat Edensee Lake Resort & Spa",
    "name_en": "Dalat Edensee Lake Resort",
    "category": "accommodation",
    "lat": 11.8847,
    "lon": 108.4172,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "spa"
    ],
    "source_url": "https://www.booking.com/hotel/vn/dalat-eden-lake-resort-spa.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, resort, spa.",
    "reception_hours": "24/7"
  },
  "da-lat:poi:029": {
    "poi_id": "da-lat:poi:029",
    "destination_id": "da-lat",
    "name_vi": "The Dalat Palace Heritage",
    "name_en": "Dalat Palace Heritage Hotel",
    "category": "accommodation",
    "lat": 11.9381,
    "lon": 108.4411,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "luxury"
    ],
    "source_url": "https://www.booking.com/hotel/vn/dalat-palace.en-gb.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel, luxury.",
    "reception_hours": "24/7"
  },
  "da-lat:poi:030": {
    "poi_id": "da-lat:poi:030",
    "destination_id": "da-lat",
    "name_vi": "Binh An Village",
    "name_en": "Binh An Village Resort Dalat",
    "category": "accommodation",
    "lat": 11.8986,
    "lon": 108.4231,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "lake"
    ],
    "source_url": "https://dalat.vn/en/binhanvillageresort",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, resort, lake.",
    "reception_hours": "24/7"
  },
  "da-lat:poi:031": {
    "poi_id": "da-lat:poi:031",
    "destination_id": "da-lat",
    "name_vi": "Hali Hotel Đà Lạt",
    "name_en": "Hali Hotel Da Lat - City Center",
    "category": "accommodation",
    "lat": 11.941142,
    "lon": 108.43328,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.booking.com/hotel/vn/hali-da-lat-thanh-pho-da-lat.en-gb.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:032": {
    "poi_id": "da-lat:poi:032",
    "destination_id": "da-lat",
    "name_vi": "Dream Boutique Hotel Đà Lạt",
    "name_en": "Dream Boutique Hotel Da Lat",
    "category": "accommodation",
    "lat": 11.939352,
    "lon": 108.462366,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "boutique"
    ],
    "source_url": "https://www.tiket.com/id-id/hotel/vietnam/dream-boutique-hotel-da-lat-712001733527325271",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:033": {
    "poi_id": "da-lat:poi:033",
    "destination_id": "da-lat",
    "name_vi": "Nature Hotel - Lê Đại Hành",
    "name_en": "Nature Hotel - Le Dai Hanh",
    "category": "accommodation",
    "lat": 11.938567,
    "lon": 108.438744,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.google.com/travel/hotels/entity/ChkIm9rgpevQycBEGg0vZy8xMXg4amRtX2RqEAE?gsas=1",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:034": {
    "poi_id": "da-lat:poi:034",
    "destination_id": "da-lat",
    "name_vi": "Saigon's Book Hotel Đà Lạt",
    "name_en": "Saigon's Book Hotel Dalat",
    "category": "accommodation",
    "lat": 11.951243,
    "lon": 108.4542,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel"
    ],
    "source_url": "https://dalat.vn/en/saigonbook",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:035": {
    "poi_id": "da-lat:poi:035",
    "destination_id": "da-lat",
    "name_vi": "Khách sạn The Western Hill",
    "name_en": "The Western Hill Dalat Hotel",
    "category": "accommodation",
    "lat": 11.94536,
    "lon": 108.434594,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.booking.com/hotel/vn/the-western-hill-hotel.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:036": {
    "poi_id": "da-lat:poi:036",
    "destination_id": "da-lat",
    "name_vi": "Khách sạn Saphir Dalat",
    "name_en": "Saphir Dalat Hotel",
    "category": "accommodation",
    "lat": 11.941899,
    "lon": 108.434724,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://in.trip.com/hotels/dalat-hotel-detail-707236/saphir-dalat-hotel/",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:037": {
    "poi_id": "da-lat:poi:037",
    "destination_id": "da-lat",
    "name_vi": "Sandals Mimosa Đà Lạt",
    "name_en": "Sandals Mimosa Hotel Dalat",
    "category": "accommodation",
    "lat": 11.946265,
    "lon": 108.434956,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.klook.com/hotels/detail/1966616-sandals-mimosa/",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:038": {
    "poi_id": "da-lat:poi:038",
    "destination_id": "da-lat",
    "name_vi": "Len Hotel Đà Lạt",
    "name_en": "Len Hotel Dalat",
    "category": "accommodation",
    "lat": 11.947065,
    "lon": 108.440448,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "boutique"
    ],
    "source_url": "https://www.agoda.com/len-s-hotel/hotel/dalat-vn.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:039": {
    "poi_id": "da-lat:poi:039",
    "destination_id": "da-lat",
    "name_vi": "Grand Mercure Đà Lạt",
    "name_en": "Grand Mercure Dalat",
    "category": "accommodation",
    "lat": 11.945171,
    "lon": 108.45944,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "resort"
    ],
    "source_url": "https://www.booking.com/hotel/vn/mercure-da-lat-resort.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "da-lat:poi:040": {
    "poi_id": "da-lat:poi:040",
    "destination_id": "da-lat",
    "name_vi": "Mo Stay Forest Resort",
    "name_en": "Mo Stay Forest Resort Dalat",
    "category": "accommodation",
    "lat": 11.886597,
    "lon": 108.408939,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "forest",
      "villa"
    ],
    "source_url": "https://www.booking.com/hotel/vn/mo-stay-forest-resort-thanh-pho-da-lat.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:001": {
    "poi_id": "nha-trang:poi:001",
    "destination_id": "nha-trang",
    "name_vi": "Tháp Bà Ponagar",
    "name_en": "Po Nagar Cham Towers",
    "category": "sightseeing",
    "lat": 12.2654,
    "lon": 109.1958,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "history",
      "culture",
      "cham_heritage"
    ],
    "source_url": "https://en.wikipedia.org/wiki/Po_Nagar",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Quần thể đền tháp Chăm Pa cổ kính trên đồi Cù Lao nhìn ra sông Cái.",
    "best_time_to_visit": "07:30 - 09:30"
  },
  "nha-trang:poi:002": {
    "poi_id": "nha-trang:poi:002",
    "destination_id": "nha-trang",
    "name_vi": "Viện Hải dương học Nha Trang",
    "name_en": "Institute of Oceanography",
    "category": "sightseeing",
    "lat": 12.2064,
    "lon": 109.2155,
    "opening_hours": "Mo-Su 06:00-18:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 40000,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "marine",
      "education",
      "museum"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Vi%E1%BB%87n_H%E1%BA%A3i_d%C6%B0%C6%A1ng_h%E1%BB%8Dc",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Hơn 20.000 mẫu vật sinh vật biển và bộ xương cá voi khổng lồ dài 26m.",
    "best_time_to_visit": "08:30 - 11:00"
  },
  "nha-trang:poi:003": {
    "poi_id": "nha-trang:poi:003",
    "destination_id": "nha-trang",
    "name_vi": "VinWonders Nha Trang",
    "name_en": "VinWonders Nha Trang",
    "category": "sightseeing",
    "lat": 12.2189,
    "lon": 109.2436,
    "opening_hours": "Mo-Su 09:00-20:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "amusement_park",
      "entertainment",
      "island"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Amusement_and_mud_bath_parks",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Công viên giải trí trên đảo Hòn Tre với cáp treo vượt biển kỷ lục.",
    "best_time_to_visit": "13:30 - 19:30"
  },
  "nha-trang:poi:004": {
    "poi_id": "nha-trang:poi:004",
    "destination_id": "nha-trang",
    "name_vi": "Hòn Tằm",
    "name_en": "Hon Tam Island",
    "category": "sightseeing",
    "lat": 12.1811,
    "lon": 109.2439,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "island",
      "beach",
      "mud_bath"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%C3%B2n_T%E1%BA%B1m",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, island, beach, mud_bath."
  },
  "nha-trang:poi:005": {
    "poi_id": "nha-trang:poi:005",
    "destination_id": "nha-trang",
    "name_vi": "Hòn Chồng",
    "name_en": "Hon Chong Promontory",
    "category": "sightseeing",
    "lat": 12.2719,
    "lon": 109.2056,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "rocks",
      "photography"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%C3%B2n_Ch%E1%BB%93ng",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, rocks, photography."
  },
  "nha-trang:poi:006": {
    "poi_id": "nha-trang:poi:006",
    "destination_id": "nha-trang",
    "name_vi": "Đảo Khỉ — Hòn Lao",
    "name_en": "Monkey Island Hon Lao",
    "category": "sightseeing",
    "lat": 12.3556,
    "lon": 109.2139,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "island",
      "wildlife",
      "monkeys"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Further_afield",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, island, wildlife, monkeys."
  },
  "nha-trang:poi:007": {
    "poi_id": "nha-trang:poi:007",
    "destination_id": "nha-trang",
    "name_vi": "Hòn Miễu — đảo Trí Nguyên",
    "name_en": "Hon Mieu Island",
    "category": "sightseeing",
    "lat": 12.215,
    "lon": 109.2242,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "island",
      "aquarium"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%C3%B2n_Mi%E1%BB%85u",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, island, aquarium."
  },
  "nha-trang:poi:008": {
    "poi_id": "nha-trang:poi:008",
    "destination_id": "nha-trang",
    "name_vi": "Hòn Mun",
    "name_en": "Hon Mun Island",
    "category": "sightseeing",
    "lat": 12.1694,
    "lon": 109.3039,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "island",
      "marine_reserve"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/H%C3%B2n_Mun",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, island, marine_reserve."
  },
  "nha-trang:poi:009": {
    "poi_id": "nha-trang:poi:009",
    "destination_id": "nha-trang",
    "name_vi": "Chùa Long Sơn",
    "name_en": "Long Son Pagoda",
    "category": "sightseeing",
    "lat": 12.2506,
    "lon": 109.1808,
    "opening_hours": "Mo-Su 06:00-18:00",
    "opening_hours_status": "verified",
    "ticket_price_vnd": 0,
    "price_status": "verified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "religion",
      "temple",
      "buddha"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Ch%C3%B9a_Long_S%C6%A1n_%28Nha_Trang%29",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Tượng Kim Thân Phật Tổ trắng uy nghiêm trên đỉnh đồi Trại Thủy.",
    "best_time_to_visit": "08:00 - 10:00"
  },
  "nha-trang:poi:010": {
    "poi_id": "nha-trang:poi:010",
    "destination_id": "nha-trang",
    "name_vi": "Tháp Trầm Hương",
    "name_en": "Tram Huong Tower",
    "category": "sightseeing",
    "lat": 12.2403,
    "lon": 109.1961,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "architecture",
      "landmark",
      "beach"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Th%C3%A1p_Tr%E1%BA%A7m_H%C6%B0%C6%A1ng",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng architecture, landmark, beach."
  },
  "nha-trang:poi:011": {
    "poi_id": "nha-trang:poi:011",
    "destination_id": "nha-trang",
    "name_vi": "Bãi biển Trần Phú — bãi biển Nha Trang",
    "name_en": "Tran Phu Beach",
    "category": "sightseeing",
    "lat": 12.2389,
    "lon": 109.1967,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "beach",
      "swimming",
      "walking"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Beaches",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, beach, swimming, walking."
  },
  "nha-trang:poi:012": {
    "poi_id": "nha-trang:poi:012",
    "destination_id": "nha-trang",
    "name_vi": "Nhà thờ Núi — Nhà thờ chính tòa Kitô Vua",
    "name_en": "Christ the King Cathedral",
    "category": "sightseeing",
    "lat": 12.2475,
    "lon": 109.1883,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "religion",
      "church",
      "architecture"
    ],
    "source_url": "https://en.wikipedia.org/wiki/Christ_the_King_Cathedral,_Nha_Trang",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, religion, church, architecture."
  },
  "nha-trang:poi:013": {
    "poi_id": "nha-trang:poi:013",
    "destination_id": "nha-trang",
    "name_vi": "Ga Nha Trang",
    "name_en": "Nha Trang Railway Station",
    "category": "sightseeing",
    "lat": 12.2503,
    "lon": 109.1836,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "history",
      "railway",
      "architecture"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/Ga_Nha_Trang",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng history, railway, architecture."
  },
  "nha-trang:poi:014": {
    "poi_id": "nha-trang:poi:014",
    "destination_id": "nha-trang",
    "name_vi": "Bãi biển Dốc Lết",
    "name_en": "Doc Let Beach",
    "category": "sightseeing",
    "lat": 12.5539,
    "lon": 109.2319,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "beach",
      "white_sand"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/D%E1%BB%91c_L%E1%BA%BFt",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, beach, white_sand."
  },
  "nha-trang:poi:015": {
    "poi_id": "nha-trang:poi:015",
    "destination_id": "nha-trang",
    "name_vi": "Vịnh Vân Phong",
    "name_en": "Van Phong Bay",
    "category": "sightseeing",
    "lat": 12.6,
    "lon": 109.3,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "bay",
      "scenery"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/V%E1%BB%8Bnh_V%C3%A2n_Phong",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, bay, scenery."
  },
  "nha-trang:poi:016": {
    "poi_id": "nha-trang:poi:016",
    "destination_id": "nha-trang",
    "name_vi": "Vịnh Ninh Vân",
    "name_en": "Ninh Van Bay",
    "category": "sightseeing",
    "lat": 12.3667,
    "lon": 109.2833,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "bay",
      "resort"
    ],
    "source_url": "https://vi.wikipedia.org/wiki/V%E1%BB%8Bnh_Ninh_V%C3%A2n",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, bay, resort."
  },
  "nha-trang:poi:017": {
    "poi_id": "nha-trang:poi:017",
    "destination_id": "nha-trang",
    "name_vi": "Bãi Dài — khu vực Cam Lâm/Cam Ranh",
    "name_en": "Bai Dai Beach",
    "category": "sightseeing",
    "lat": 12.0833,
    "lon": 109.2,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "beach",
      "seafood"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Beaches",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, beach, seafood."
  },
  "nha-trang:poi:018": {
    "poi_id": "nha-trang:poi:018",
    "destination_id": "nha-trang",
    "name_vi": "Làng nghề Trường Sơn",
    "name_en": "Truong Son Craft Village",
    "category": "sightseeing",
    "lat": 12.2136,
    "lon": 109.2005,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "culture",
      "craft",
      "traditional"
    ],
    "source_url": "https://mapcarta.com/N11929829169",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng culture, craft, traditional."
  },
  "nha-trang:poi:019": {
    "poi_id": "nha-trang:poi:019",
    "destination_id": "nha-trang",
    "name_vi": "Khu du lịch Con Sẻ Tre",
    "name_en": "Con Se Tre Island Resort",
    "category": "sightseeing",
    "lat": 12.21,
    "lon": 109.2189,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "nature",
      "island",
      "bamboo"
    ],
    "source_url": "https://en.wikipedia.org/wiki/Nha_Trang_%28city%29#Tourist_attractions",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng nature, island, bamboo."
  },
  "nha-trang:poi:020": {
    "poi_id": "nha-trang:poi:020",
    "destination_id": "nha-trang",
    "name_vi": "Sailing Club Nha Trang",
    "name_en": "Sailing Club Nha Trang",
    "category": "restaurant",
    "lat": 12.2356,
    "lon": 109.1972,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "bar",
      "nightlife",
      "beach"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, bar, nightlife, beach."
  },
  "nha-trang:poi:021": {
    "poi_id": "nha-trang:poi:021",
    "destination_id": "nha-trang",
    "name_vi": "Lạc Cảnh",
    "name_en": "Lac Canh Beef Restaurant",
    "category": "restaurant",
    "lat": 12.2558,
    "lon": 109.1931,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "bbq",
      "beef",
      "seafood"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Đặc sản nem nướng Ninh Hòa trứ danh với nước chấm tương đậu bí truyền.",
    "best_time_to_visit": "11:30 - 13:00"
  },
  "nha-trang:poi:022": {
    "poi_id": "nha-trang:poi:022",
    "destination_id": "nha-trang",
    "name_vi": "Ẩm thực chay Bồ Đề Sao",
    "name_en": "Bo De Sao Vegetarian",
    "category": "restaurant",
    "lat": 12.2472,
    "lon": 109.1906,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "vegetarian",
      "local_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, vegetarian, local_food."
  },
  "nha-trang:poi:023": {
    "poi_id": "nha-trang:poi:023",
    "destination_id": "nha-trang",
    "name_vi": "Huyền Hương — Bánh Căn 37",
    "name_en": "Huyen Huong Banh Can",
    "category": "restaurant",
    "lat": 12.2486,
    "lon": 109.1917,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "street_food",
      "specialty"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, street_food, specialty."
  },
  "nha-trang:poi:024": {
    "poi_id": "nha-trang:poi:024",
    "destination_id": "nha-trang",
    "name_vi": "Mì Quảng 82",
    "name_en": "Mi Quang 82",
    "category": "restaurant",
    "lat": 12.2447,
    "lon": 109.1889,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "noodles",
      "local_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Eat",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, noodles, local_food."
  },
  "nha-trang:poi:025": {
    "poi_id": "nha-trang:poi:025",
    "destination_id": "nha-trang",
    "name_vi": "Alpaca Coffee",
    "name_en": "Alpaca Homestyle Cafe",
    "category": "restaurant",
    "lat": 12.2389,
    "lon": 109.1944,
    "opening_hours": null,
    "opening_hours_status": "unverified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "restaurant",
      "cafe",
      "western_food"
    ],
    "source_url": "https://en.wikivoyage.org/wiki/Nha_Trang#Coffee_shops",
    "license": "CC BY-SA 4.0",
    "verified_at": "2026-11-01",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng restaurant, cafe, western_food."
  },
  "nha-trang:poi:026": {
    "poi_id": "nha-trang:poi:026",
    "destination_id": "nha-trang",
    "name_vi": "Novotel Nha Trang",
    "name_en": "Novotel Nha Trang",
    "category": "accommodation",
    "lat": 12.2406,
    "lon": 109.1964,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "beachfront"
    ],
    "source_url": "https://www.booking.com/hotel/vn/novotel-nhatrang.html",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel, beachfront.",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:027": {
    "poi_id": "nha-trang:poi:027",
    "destination_id": "nha-trang",
    "name_vi": "Sheraton Nha Trang Hotel & Spa",
    "name_en": "Sheraton Nha Trang",
    "category": "accommodation",
    "lat": 12.2458,
    "lon": 109.1961,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "luxury"
    ],
    "source_url": "https://www.traveloka.com/en-en/hotel/vietnam/sheraton-nha-trang-hotel--spa-1000000326999",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel, luxury.",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:028": {
    "poi_id": "nha-trang:poi:028",
    "destination_id": "nha-trang",
    "name_vi": "Citadines Bayfront Nha Trang",
    "name_en": "Citadines Bayfront Nha Trang",
    "category": "accommodation",
    "lat": 12.2372,
    "lon": 109.1969,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "apartment"
    ],
    "source_url": "https://www.booking.com/hotel/vn/citadines-bayfront-nha-trang-nha-trang.html",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-11-20",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel, apartment.",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:029": {
    "poi_id": "nha-trang:poi:029",
    "destination_id": "nha-trang",
    "name_vi": "Nha Trang Lodge Hotel",
    "name_en": "Nha Trang Lodge Hotel",
    "category": "accommodation",
    "lat": 12.2417,
    "lon": 109.1961,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel"
    ],
    "source_url": "https://www.booking.com/hotel/vn/nha-trang-lodge.html",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-11-20",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel.",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:030": {
    "poi_id": "nha-trang:poi:030",
    "destination_id": "nha-trang",
    "name_vi": "Viễn Đông Hotel",
    "name_en": "Vien Dong Hotel Nha Trang",
    "category": "accommodation",
    "lat": 12.2433,
    "lon": 109.1947,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel"
    ],
    "source_url": "https://www.booking.com/hotel/vn/vien-dong-nha-trang.vi.html",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-12-02",
    "highlight_note": "Điểm nổi bật theo gợi ý AI: đặc trưng accommodation, hotel.",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:031": {
    "poi_id": "nha-trang:poi:031",
    "destination_id": "nha-trang",
    "name_vi": "Khách sạn Florida Nha Trang",
    "name_en": "Florida Hotel Nha Trang",
    "category": "accommodation",
    "lat": 12.249654,
    "lon": 109.190281,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.traveloka.com/en-en/hotel/vietnam/florida-nha-trang-hotel--spa-9000000134497",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:032": {
    "poi_id": "nha-trang:poi:032",
    "destination_id": "nha-trang",
    "name_vi": "Ibis Styles Nha Trang",
    "name_en": "Ibis Styles Nha Trang",
    "category": "accommodation",
    "lat": 12.237861,
    "lon": 109.195085,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.booking.com/hotel/vn/ibis-styles-nha-trang.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:033": {
    "poi_id": "nha-trang:poi:033",
    "destination_id": "nha-trang",
    "name_vi": "The Sapphire Marina Nha Trang",
    "name_en": "The Sapphire Marina Nha Trang",
    "category": "accommodation",
    "lat": 12.23884,
    "lon": 109.196153,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "beachfront"
    ],
    "source_url": "https://www.skyscanner.com.hk/hotels/vietnam/nha-trang-hotels/the-sapphire-marina-nha-trang/ht-218558691",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:034": {
    "poi_id": "nha-trang:poi:034",
    "destination_id": "nha-trang",
    "name_vi": "Khách sạn The Summer Nha Trang",
    "name_en": "The Summer Hotel Nha Trang",
    "category": "accommodation",
    "lat": 12.236513,
    "lon": 109.194013,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "city-center"
    ],
    "source_url": "https://www.hotels.com/ho360055/the-summer-hotel-nha-trang-vietnam/",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:035": {
    "poi_id": "nha-trang:poi:035",
    "destination_id": "nha-trang",
    "name_vi": "Hon Chong Retreat Hotel",
    "name_en": "Hon Chong Retreat Hotel",
    "category": "accommodation",
    "lat": 12.275732,
    "lon": 109.201719,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "hon-chong"
    ],
    "source_url": "https://www.booking.com/hotel/vn/volga-nha-trang.html",
    "license": "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.",
    "verified_at": "2026-11-20",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:036": {
    "poi_id": "nha-trang:poi:036",
    "destination_id": "nha-trang",
    "name_vi": "Galina Hotel & Spa Nha Trang",
    "name_en": "Galina Hotel & Spa Nha Trang",
    "category": "accommodation",
    "lat": 12.237544,
    "lon": 109.19531,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "hotel",
      "spa",
      "city-center"
    ],
    "source_url": "https://www.booking.com/hotel/vn/galina-hotel-spa.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:037": {
    "poi_id": "nha-trang:poi:037",
    "destination_id": "nha-trang",
    "name_vi": "Vinpearl Resort Nha Trang",
    "name_en": "Vinpearl Resort Nha Trang",
    "category": "accommodation",
    "lat": 12.221438,
    "lon": 109.246136,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "island",
      "hon-tre"
    ],
    "source_url": "https://vinpearl.com/en/hotels/vinpearl-resort-nha-trang/rooms",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:038": {
    "poi_id": "nha-trang:poi:038",
    "destination_id": "nha-trang",
    "name_vi": "Amiana Resort and Villas Nha Trang",
    "name_en": "Amiana Resort and Villas Nha Trang",
    "category": "accommodation",
    "lat": 12.295209,
    "lon": 109.233872,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "villa",
      "beachfront"
    ],
    "source_url": "https://www.booking.com/hotel/vn/worldhotel-amiana-nha-trang.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:039": {
    "poi_id": "nha-trang:poi:039",
    "destination_id": "nha-trang",
    "name_vi": "Villa Le Corail, A Gran Meliá Hotel",
    "name_en": "Villa Le Corail, A Gran Melia Hotel",
    "category": "accommodation",
    "lat": 12.302674,
    "lon": 109.239288,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "villa",
      "beachfront"
    ],
    "source_url": "https://www.booking.com/hotel/vn/villa-le-corail-a-gran-melia-hotel.en-gb.html",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  },
  "nha-trang:poi:040": {
    "poi_id": "nha-trang:poi:040",
    "destination_id": "nha-trang",
    "name_vi": "Six Senses Ninh Vân Bay",
    "name_en": "Six Senses Ninh Van Bay",
    "category": "accommodation",
    "lat": 12.35894,
    "lon": 109.277685,
    "opening_hours": "24/7",
    "opening_hours_status": "verified",
    "ticket_price_vnd": null,
    "price_status": "unverified",
    "avg_visit_minutes": null,
    "tags": [
      "accommodation",
      "resort",
      "villa",
      "bay"
    ],
    "source_url": "https://www.lastminute.com/hotels/vietnam/ninh-van/six-senses-ninh-van-bay_hid-231971",
    "license": "All Rights Reserved (Proprietary)",
    "verified_at": "2026-12-02",
    "reception_hours": "24/7"
  }
};

export function lookupCatalogPoi(destinationId: string, poiId: string): CatalogPoi | null {
  if (POI_CATALOG[poiId]) {
    return POI_CATALOG[poiId];
  }
  const prefixedId = `${destinationId}:${poiId}`;
  if (POI_CATALOG[prefixedId]) {
    return POI_CATALOG[prefixedId];
  }
  return null;
}

export function getDestinationBounds(destinationId: string): DestinationBounds | null {
  return DESTINATION_BOUNDS[destinationId] ?? null;
}

export function getGeographyHint(destinationId: string): GeographyHint {
  return GEOGRAPHY_HINTS[destinationId] ?? "generic";
}

export const mockPoiCatalog: Record<string, CatalogPoi> = POI_CATALOG;
