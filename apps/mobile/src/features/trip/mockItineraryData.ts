import type {
  DestinationId,
  ItineraryBundleContract,
  ItineraryScenarioId,
  PoiMetadata
} from "./models/itineraryContracts";

export const mockPoiCatalog: Record<string, PoiMetadata> = {
  // Đà Lạt POIs
  "da-lat:poi:001": {
    poi_id: "da-lat:poi:001",
    destination_id: "da-lat",
    name_vi: "Thác Datanla",
    name_en: "Datanla Waterfall",
    category: "sightseeing",
    lat: 11.9028,
    lon: 108.4489,
    opening_hours: "Mo-Su 07:30-17:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 120000,
    price_status: "verified",
    avg_visit_minutes: 90,
    tags: ["nature", "waterfall", "adventure"],
    source_url: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Trải nghiệm máng trượt xuyên rừng thông dài nhất Đông Nam Á.",
    best_time_to_visit: "08:00 - 11:00 (nắng đẹp, không trơn trượt)"
  },
  "da-lat:poi:002": {
    poi_id: "da-lat:poi:002",
    destination_id: "da-lat",
    name_vi: "Ga Đà Lạt",
    name_en: "Da Lat Railway Station",
    category: "sightseeing",
    lat: 11.9417,
    lon: 108.4549,
    opening_hours: null,
    opening_hours_status: "unverified",
    ticket_price_vnd: null,
    price_status: "unverified",
    avg_visit_minutes: 45,
    tags: ["history", "photography", "architecture"],
    source_url: "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Nhà ga xe lửa cổ kính nhất Đông Dương với kiến trúc Art Deco.",
    best_time_to_visit: "08:30 - 10:30"
  },
  "da-lat:poi:003": {
    poi_id: "da-lat:poi:003",
    destination_id: "da-lat",
    name_vi: "Dinh III Bảo Đại",
    name_en: "Bao Dai Summer Palace",
    category: "sightseeing",
    lat: 11.9304,
    lon: 108.4294,
    opening_hours: "Mo-Su 07:00-17:30",
    opening_hours_status: "verified",
    ticket_price_vnd: 30000,
    price_status: "verified",
    avg_visit_minutes: 60,
    tags: ["history", "culture", "palace"],
    source_url: "https://vi.wikipedia.org/wiki/Dinh_III",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Biệt điện mùa hè của vị hoàng đế cuối cùng triều Nguyễn.",
    best_time_to_visit: "09:00 - 11:30"
  },
  "da-lat:poi:004": {
    poi_id: "da-lat:poi:004",
    destination_id: "da-lat",
    name_vi: "Hồ Tuyền Lâm",
    name_en: "Tuyen Lam Lake",
    category: "sightseeing",
    lat: 11.89,
    lon: 108.425,
    opening_hours: null,
    opening_hours_status: "unverified",
    ticket_price_vnd: null,
    price_status: "unverified",
    avg_visit_minutes: 60,
    tags: ["nature", "lake", "relaxation"],
    source_url: "https://vi.wikipedia.org/wiki/H%E1%BB%93_Tuy%E1%BB%81n_L%C3%A2m",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Hồ nước ngọt lớn nhất Đà Lạt, bao quanh bởi rừng thông nguyên sinh.",
    best_time_to_visit: "15:00 - 17:00 (hoàng hôn mặt hồ)"
  },
  "da-lat:poi:007": {
    poi_id: "da-lat:poi:007",
    destination_id: "da-lat",
    name_vi: "Biệt thự Hằng Nga — Crazy House",
    name_en: "Crazy House Dalat",
    category: "sightseeing",
    lat: 11.935,
    lon: 108.4308,
    opening_hours: "Mo-Su 08:30-18:30",
    opening_hours_status: "verified",
    ticket_price_vnd: 80000,
    price_status: "verified",
    avg_visit_minutes: 75,
    tags: ["architecture", "art", "photography"],
    source_url: "https://vi.wikipedia.org/wiki/Bi%E1%BB%87t_th%E1%BB%B1_H%E1%BA%B1ng_Nga",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Kiến trúc siêu thực được báo giới quốc tế bình chọn vào top kỳ lạ nhất thế giới.",
    best_time_to_visit: "14:00 - 16:00"
  },
  "da-lat:poi:008": {
    poi_id: "da-lat:poi:008",
    destination_id: "da-lat",
    name_vi: "Chợ Đêm Đà Lạt",
    name_en: "Da Lat Night Market",
    category: "sightseeing",
    lat: 11.9425,
    lon: 108.4372,
    opening_hours: "Mo-Su 17:00-23:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 0,
    price_status: "verified",
    avg_visit_minutes: 90,
    tags: ["shopping", "nightlife", "street_food"],
    source_url: "https://vi.wikipedia.org/wiki/Ch%E1%BB%A3_%C4%90%C3%A0_L%E1%BA%A1t",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Khu chợ sầm uất với đặc sản bánh tráng nướng, sữa đậu nành nóng.",
    best_time_to_visit: "18:30 - 21:00"
  },
  "da-lat:poi:009": {
    poi_id: "da-lat:poi:009",
    destination_id: "da-lat",
    name_vi: "Hồ Xuân Hương",
    name_en: "Xuan Huong Lake",
    category: "sightseeing",
    lat: 11.9411,
    lon: 108.4442,
    opening_hours: "Mo-Su 00:00-24:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 0,
    price_status: "verified",
    avg_visit_minutes: 60,
    tags: ["nature", "lake", "walking"],
    source_url: "https://vi.wikipedia.org/wiki/H%E1%BB%93_Xu%C3%A2n_H%C6%B0%C6%A1ng",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Trái tim của thành phố sương mù, lý tưởng để đạp vịt và đi dạo bình minh.",
    best_time_to_visit: "06:30 - 08:00 hoặc 16:30 - 18:00"
  },
  "da-lat:poi:012": {
    poi_id: "da-lat:poi:012",
    destination_id: "da-lat",
    name_vi: "Thung lũng Tình Yêu",
    name_en: "Valley of Love",
    category: "sightseeing",
    lat: 11.9778,
    lon: 108.4503,
    opening_hours: "Mo-Su 07:30-22:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 260000,
    price_status: "verified",
    avg_visit_minutes: 120,
    tags: ["romantic", "nature", "garden"],
    source_url: "https://vi.wikipedia.org/wiki/Thung_l%C5%A9ng_T%C3%ACnh_Y%C3%AAu",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Khu du lịch sinh thái lãng mạn với cầu kính 7D và đồi hoa rực rỡ.",
    best_time_to_visit: "08:00 - 11:00"
  },
  "da-lat:poi:021": {
    poi_id: "da-lat:poi:021",
    destination_id: "da-lat",
    name_vi: "Curry Chaaa",
    name_en: "Curry Chaaa",
    category: "restaurant",
    lat: 11.9439,
    lon: 108.435,
    opening_hours: "Mo-Su 10:30-21:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 65000,
    price_status: "verified",
    avg_visit_minutes: 60,
    tags: ["food", "curry", "lunch"],
    source_url: "data/destinations/da-lat/pois.yaml",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Quán cà ri Nhật ấm cúng phù hợp tiết trời se lạnh.",
    best_time_to_visit: "11:30 - 13:00"
  },
  "da-lat:poi:022": {
    poi_id: "da-lat:poi:022",
    destination_id: "da-lat",
    name_vi: "Bánh ướt lòng gà LONG",
    name_en: "Long Steamed Rice Rolls",
    category: "restaurant",
    lat: 11.9472,
    lon: 108.4394,
    opening_hours: null,
    opening_hours_status: "unverified",
    ticket_price_vnd: null,
    price_status: "unverified",
    avg_visit_minutes: 45,
    tags: ["food", "specialty", "street_food"],
    source_url: "data/destinations/da-lat/pois.yaml",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Món ăn đặc sản nức tiếng Đà Lạt với lòng gà dai giòn và nước mắm chua ngọt.",
    best_time_to_visit: "07:00 - 10:00"
  },

  // Nha Trang POIs
  "nha-trang:poi:001": {
    poi_id: "nha-trang:poi:001",
    destination_id: "nha-trang",
    name_vi: "Tháp Bà Ponagar",
    name_en: "Po Nagar Cham Towers",
    category: "sightseeing",
    lat: 12.2654,
    lon: 109.1958,
    opening_hours: "Mo-Su 07:00-17:30",
    opening_hours_status: "verified",
    ticket_price_vnd: 30000,
    price_status: "verified",
    avg_visit_minutes: 60,
    tags: ["history", "culture", "cham_heritage"],
    source_url: "https://en.wikipedia.org/wiki/Po_Nagar",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Quần thể đền tháp Chăm Pa cổ kính trên đồi Cù Lao nhìn ra sông Cái.",
    best_time_to_visit: "07:30 - 09:30"
  },
  "nha-trang:poi:002": {
    poi_id: "nha-trang:poi:002",
    destination_id: "nha-trang",
    name_vi: "Viện Hải dương học Nha Trang",
    name_en: "Institute of Oceanography",
    category: "sightseeing",
    lat: 12.2064,
    lon: 109.2155,
    opening_hours: "Mo-Su 06:00-18:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 40000,
    price_status: "verified",
    avg_visit_minutes: 90,
    tags: ["marine", "education", "museum"],
    source_url: "https://vi.wikipedia.org/wiki/Vi%E1%BB%87n_H%E1%BA%A3i_d%C6%B0%C6%A1ng_h%E1%BB%8Dc",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Hơn 20.000 mẫu vật sinh vật biển và bộ xương cá voi khổng lồ dài 26m.",
    best_time_to_visit: "08:30 - 11:00"
  },
  "nha-trang:poi:003": {
    poi_id: "nha-trang:poi:003",
    destination_id: "nha-trang",
    name_vi: "VinWonders Nha Trang",
    name_en: "VinWonders Nha Trang",
    category: "sightseeing",
    lat: 12.2189,
    lon: 109.2436,
    opening_hours: "Mo-Su 09:00-20:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 800000,
    price_status: "verified",
    avg_visit_minutes: 240,
    tags: ["amusement_park", "entertainment", "island"],
    source_url: "https://en.wikivoyage.org/wiki/Nha_Trang#Amusement_and_mud_bath_parks",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Công viên giải trí trên đảo Hòn Tre với cáp treo vượt biển kỷ lục.",
    best_time_to_visit: "13:30 - 19:30"
  },
  "nha-trang:poi:009": {
    poi_id: "nha-trang:poi:009",
    destination_id: "nha-trang",
    name_vi: "Chùa Long Sơn",
    name_en: "Long Son Pagoda",
    category: "sightseeing",
    lat: 12.2505,
    lon: 109.1798,
    opening_hours: "Mo-Su 06:00-19:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 0,
    price_status: "verified",
    avg_visit_minutes: 45,
    tags: ["culture", "religion", "pagoda"],
    source_url: "https://vi.wikipedia.org/wiki/Ch%C3%B9a_Long_S%C6%A1n",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Tượng Kim Thân Phật Tổ trắng uy nghiêm trên đỉnh đồi Trại Thủy.",
    best_time_to_visit: "08:00 - 10:00"
  },
  "nha-trang:poi:021": {
    poi_id: "nha-trang:poi:021",
    destination_id: "nha-trang",
    name_vi: "Nem nướng Đặng Văn Quyên",
    name_en: "Dang Van Quyen Grilled Pork",
    category: "restaurant",
    lat: 12.253,
    lon: 109.1915,
    opening_hours: "Mo-Su 10:00-21:30",
    opening_hours_status: "verified",
    ticket_price_vnd: 55000,
    price_status: "verified",
    avg_visit_minutes: 45,
    tags: ["food", "specialty", "street_food"],
    source_url: "data/destinations/nha-trang/pois.yaml",
    license: "CC BY-SA 4.0",
    verified_at: "01/11/2026",
    highlight_note: "Đặc sản nem nướng Ninh Hòa trứ danh với nước chấm tương đậu bí truyền.",
    best_time_to_visit: "11:30 - 13:00"
  }
};

export function getScenarioBundle(
  destinationId: DestinationId,
  scenario: ItineraryScenarioId
): ItineraryBundleContract {
  if (destinationId === "nha-trang") {
    return buildNhaTrangBundle(scenario);
  }
  return buildDaLatBundle(scenario);
}

function buildDaLatBundle(scenario: ItineraryScenarioId): ItineraryBundleContract {
  const isViolations = scenario === "violations";
  const isNullPrices = scenario === "null_prices";
  const isRouteUnknown = scenario === "route_unknown";
  const isWeatherUnavailable = scenario === "weather_unavailable";
  const isMaxRoundsExhausted = scenario === "max_rounds_exhausted";

  const validation_status =
    scenario === "valid" ? "valid" : scenario === "null_prices" ? "warning" : "invalid";
  const is_valid = scenario === "valid";
  const planner_rounds_used = isMaxRoundsExhausted ? 4 : isViolations ? 2 : 1;
  const max_rounds_limit = 4;
  const max_rounds_exhausted = isMaxRoundsExhausted;

  // Day 1 Slots
  const day1Slots = [
    {
      slot_id: "slot-dl-1-1",
      poi_id: "da-lat:poi:001", // Thác Datanla (hours 07:30 - 17:00)
      destination_id: "da-lat" as DestinationId,
      start_time: isViolations ? "06:30" : "08:30", // Violates opening hours in "violations"
      end_time: isViolations ? "08:00" : "10:30",
      travel_minutes_from_prev: 0,
      walking_distance_m_from_prev: 0,
      travel_mode: "car" as const,
      route_status: "verified" as const,
      route_source: "openrouteservice",
      route_verified_at: "01/11/2026",
      cost_vnd: 120000,
      cost_source: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
      price_status: "verified" as const,
      is_outdoor: true,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified" as const,
      note: "Vé bao gồm máng trượt khứ hồi"
    },
    {
      slot_id: "slot-dl-1-2",
      poi_id: "da-lat:poi:003", // Dinh III Bảo Đại
      destination_id: "da-lat" as DestinationId,
      start_time: isViolations ? "08:05" : "11:00", // Insufficient travel time in "violations" (only 5m from Datanla)
      end_time: isViolations ? "09:30" : "12:00",
      travel_minutes_from_prev: isRouteUnknown ? 20 : 18,
      walking_distance_m_from_prev: isRouteUnknown ? null : 4200,
      travel_mode: "car" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 30000,
      cost_source: "https://vi.wikipedia.org/wiki/Dinh_III",
      price_status: "verified" as const,
      is_outdoor: false,
      opening_hours: "Mo-Su 07:00-17:30",
      opening_hours_status: "verified" as const,
      note: "Ghé thăm phòng làm việc và nghỉ ngơi của vua Bảo Đại"
    },
    {
      slot_id: "slot-dl-1-3",
      poi_id: isNullPrices ? "da-lat:poi:022" : "da-lat:poi:021", // Bánh ướt lòng gà (unverified price) or Curry Chaaa
      destination_id: "da-lat" as DestinationId,
      start_time: isViolations ? "09:15" : "12:15", // Slot overlap with slot 2 in "violations" (08:05-09:30 vs 09:15)
      end_time: "13:30",
      travel_minutes_from_prev: isRouteUnknown ? 15 : 12,
      walking_distance_m_from_prev: isRouteUnknown ? null : 1600,
      travel_mode: "motorcycle" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: isNullPrices ? null : 65000,
      cost_source: isNullPrices ? null : "data/destinations/da-lat/pois.yaml",
      price_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      is_outdoor: false,
      opening_hours: isNullPrices ? null : "Mo-Su 10:30-21:00",
      opening_hours_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      note: isNullPrices ? "Giá quán ăn địa phương chưa có trên hệ thống" : "Nghỉ trưa và dùng bữa"
    },
    {
      slot_id: "slot-dl-1-4",
      poi_id: "da-lat:poi:009", // Hồ Xuân Hương (verified free)
      destination_id: "da-lat" as DestinationId,
      start_time: "14:30",
      end_time: isMaxRoundsExhausted ? "18:00" : "16:30", // Long outdoor in thunderstorm if exhausted
      travel_minutes_from_prev: isRouteUnknown ? 15 : 10,
      walking_distance_m_from_prev: isRouteUnknown ? null : 1200,
      travel_mode: "walking" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 0,
      cost_source: "https://vi.wikipedia.org/wiki/H%E1%BB%93_Xu%C3%A2n_H%C6%B0%C6%A1ng",
      price_status: "verified" as const,
      is_outdoor: true,
      opening_hours: "Mo-Su 00:00-24:00",
      opening_hours_status: "verified" as const,
      note: "Đi dạo hoặc đạp vịt ngắm cảnh bờ hồ (Miễn phí vào cổng)"
    },
    {
      slot_id: "slot-dl-1-5",
      poi_id: isNullPrices ? "da-lat:poi:002" : "da-lat:poi:008", // Ga Đà Lạt (unverified) vs Chợ Đêm (verified free)
      destination_id: "da-lat" as DestinationId,
      start_time: "17:30",
      end_time: "19:30",
      travel_minutes_from_prev: isRouteUnknown ? 12 : 8,
      walking_distance_m_from_prev: isRouteUnknown ? null : 800,
      travel_mode: "walking" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: isNullPrices ? null : 0,
      cost_source: isNullPrices ? null : "https://vi.wikipedia.org/wiki/Ch%E1%BB%A3_%C4%90%C3%A0_L%E1%BA%A1t",
      price_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      is_outdoor: true,
      opening_hours: isNullPrices ? null : "Mo-Su 17:00-23:00",
      opening_hours_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      note: isNullPrices ? "Vé tham quan chụp hình tại ga chưa xác minh" : "Khám phá ẩm thực đường phố và mua sắm lưu niệm"
    }
  ];

  // Day 2 Slots
  const day2Slots = [
    {
      slot_id: "slot-dl-2-1",
      poi_id: "da-lat:poi:007", // Biệt thự Hằng Nga
      destination_id: "da-lat" as DestinationId,
      start_time: "08:30",
      end_time: "10:15",
      travel_minutes_from_prev: 0,
      walking_distance_m_from_prev: 0,
      travel_mode: "walking" as const,
      route_status: "verified" as const,
      route_source: "openrouteservice",
      route_verified_at: "01/11/2026",
      cost_vnd: 80000,
      cost_source: "https://vi.wikipedia.org/wiki/Bi%E1%BB%87t_th%E1%BB%B1_H%E1%BA%B1ng_Nga",
      price_status: "verified" as const,
      is_outdoor: false,
      opening_hours: "Mo-Su 08:30-18:30",
      opening_hours_status: "verified" as const,
      note: "Khám phá kiến trúc nhà mạng nhện và các phòng trưng bày"
    },
    {
      slot_id: "slot-dl-2-2",
      poi_id: "da-lat:poi:004", // Hồ Tuyền Lâm
      destination_id: "da-lat" as DestinationId,
      start_time: "10:45",
      end_time: "12:30",
      travel_minutes_from_prev: isRouteUnknown ? 25 : 20,
      walking_distance_m_from_prev: isRouteUnknown ? null : 6500,
      travel_mode: "car" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 0,
      cost_source: "https://vi.wikipedia.org/wiki/H%E1%BB%93_Tuy%E1%BB%81n_L%C3%A2m",
      price_status: "verified" as const,
      is_outdoor: true,
      opening_hours: "Mo-Su 07:00-18:00",
      opening_hours_status: "verified" as const,
      note: "Thưởng ngoạn cảnh quan hồ nước và rừng thông"
    },
    {
      slot_id: "slot-dl-2-3",
      poi_id: "da-lat:poi:012", // Thung lũng Tình Yêu
      destination_id: "da-lat" as DestinationId,
      start_time: "14:00",
      end_time: "17:00",
      travel_minutes_from_prev: isRouteUnknown ? 30 : 25,
      walking_distance_m_from_prev: isRouteUnknown ? null : 8500,
      travel_mode: "car" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 260000,
      cost_source: "https://vi.wikipedia.org/wiki/Thung_l%C5%A9ng_T%C3%ACnh_Y%C3%AAu",
      price_status: "verified" as const,
      is_outdoor: true,
      opening_hours: "Mo-Su 07:30-22:00",
      opening_hours_status: "verified" as const,
      note: "Bao gồm vé vào cổng, xe điện và trải nghiệm vườn hoa"
    }
  ];

  // Day 3 Slots
  const day3Slots = [
    {
      slot_id: "slot-dl-3-1",
      poi_id: "da-lat:poi:002", // Ga Đà Lạt
      destination_id: "da-lat" as DestinationId,
      start_time: "09:00",
      end_time: "10:30",
      travel_minutes_from_prev: 0,
      walking_distance_m_from_prev: 0,
      travel_mode: "car" as const,
      route_status: "verified" as const,
      route_source: "openrouteservice",
      route_verified_at: "01/11/2026",
      cost_vnd: isNullPrices ? null : 15000,
      cost_source: "data/destinations/da-lat/pois.yaml",
      price_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      is_outdoor: false,
      opening_hours: isNullPrices ? null : "Mo-Su 07:30-17:00",
      opening_hours_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      note: "Chụp ảnh lưu niệm tại nhà ga răng cưa lịch sử"
    },
    {
      slot_id: "slot-dl-3-2",
      poi_id: "da-lat:poi:003", // Dinh III
      destination_id: "da-lat" as DestinationId,
      start_time: "11:00",
      end_time: "12:30",
      travel_minutes_from_prev: isRouteUnknown ? 20 : 15,
      walking_distance_m_from_prev: isRouteUnknown ? null : 3500,
      travel_mode: "car" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 30000,
      cost_source: "https://vi.wikipedia.org/wiki/Dinh_III",
      price_status: "verified" as const,
      is_outdoor: false,
      opening_hours: "Mo-Su 07:00-17:30",
      opening_hours_status: "verified" as const,
      note: "Tham quan kiến trúc Pháp và rừng thông bao quanh"
    }
  ];

  // Violations list
  const violations = [];
  if (isViolations) {
    violations.push(
      {
        rule: "outside_opening_hours",
        severity: "error" as const,
        slot_ref: "slot-dl-1-1",
        message: "Thời gian ghé thăm (06:30) nằm ngoài giờ mở cửa của Thác Datanla (07:30 - 17:00).",
        suggestion: "Dời giờ bắt đầu sau 07:30 để đảm bảo điểm tham quan đã mở cửa đón khách."
      },
      {
        rule: "insufficient_travel_time",
        severity: "error" as const,
        slot_ref: "slot-dl-1-2",
        message: "Thời gian di chuyển giữa Thác Datanla và Dinh III Bảo Đại chỉ có 5 phút (khoảng cách thực tế cần ít nhất 18 phút).",
        suggestion: "Tăng khoảng cách thời gian giữa hai điểm đến ít nhất 20 phút."
      },
      {
        rule: "slot_overlap",
        severity: "error" as const,
        slot_ref: "slot-dl-1-3",
        message: "Khoảng thời gian slot ăn trưa (09:15 - 13:30) bị trùng lặp với slot Dinh III Bảo Đại (08:05 - 09:30).",
        suggestion: "Điều chỉnh giờ bắt đầu slot sau 09:30 sau khi hoàn thành điểm trước."
      }
    );
  }

  if (isNullPrices) {
    violations.push(
      {
        rule: "budget_incomplete",
        severity: "warning" as const,
        slot_ref: "slot-dl-1-3",
        message: "Dự toán chưa đầy đủ (có khoản chi chưa xác minh giá tại quán Bánh ướt lòng gà LONG).",
        suggestion: "Cập nhật giá từ menu quán hoặc chuẩn bị sẵn tiền mặt dự phòng."
      },
      {
        rule: "opening_hours_unverified",
        severity: "warning" as const,
        slot_ref: "slot-dl-1-5",
        message: "Giờ mở cửa của Ga Đà Lạt chưa được xác minh từ nguồn chính thức.",
        suggestion: "Kiểm tra giờ hoạt động trực tiếp tại cổng ga trước khi đến."
      }
    );
  }

  if (isRouteUnknown) {
    violations.push({
      rule: "walking_distance_unverified",
      severity: "warning" as const,
      slot_ref: "slot-dl-1-2",
      message: "Khoảng cách và thời gian di chuyển chưa được xác minh từ dịch vụ bản đồ.",
      suggestion: "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy."
    });
  }

  if (isMaxRoundsExhausted) {
    violations.push(
      {
        rule: "pace_time_exceeded",
        severity: "error" as const,
        slot_ref: null,
        message: "Tổng thời gian hoạt động Ngày 1 vượt quá hạn mức quy định (Pace relaxed ≤ 6 giờ).",
        suggestion: "Bớt 1 điểm tham quan hoặc rút ngắn thời gian ghé thăm tại Hồ Xuân Hương."
      },
      {
        rule: "weather_hazard_rain",
        severity: "warning" as const,
        slot_ref: "slot-dl-1-4",
        message: "Cảnh báo mưa lớn (12mm/3h) trong khung giờ dạo Hồ Xuân Hương.",
        suggestion: "Chuyển sang hoạt động trong nhà như quán cà phê hoặc bảo tàng."
      }
    );
  }

  const knownTotalCost = isNullPrices ? 150000 : 585000;

  return {
    trip_id: "trip-dl-2026-demo",
    destination_id: "da-lat",
    title_vi: "Lịch trình khám phá xứ ngàn hoa Đà Lạt 3 ngày",
    days: [
      {
        day_number: 1,
        date: "2026-11-15",
        theme_vi: "Thiên nhiên thác nước & di sản văn hóa",
        weather: {
          status: isWeatherUnavailable ? "unavailable" : "ok",
          temp_c: isWeatherUnavailable ? null : 19,
          condition_vi: isWeatherUnavailable
            ? "Không có dự báo thời tiết"
            : isMaxRoundsExhausted
            ? "Mưa dông chiều"
            : "Trời se lạnh, nắng nhẹ",
          humidity_pct: isWeatherUnavailable ? null : 78,
          precipitation_mm_3h: isWeatherUnavailable ? null : isMaxRoundsExhausted ? 12 : 0,
          source: "Open-Meteo",
          verified_at: isWeatherUnavailable ? null : "01/11/2026",
          error_detail: isWeatherUnavailable ? "Dịch vụ thời tiết không phản hồi (timeout)" : null,
          next_action_vi: isWeatherUnavailable
            ? "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
            : null
        },
        slots: day1Slots
      },
      {
        day_number: 2,
        date: "2026-11-16",
        theme_vi: "Nghệ thuật kiến trúc & hồ thông đại ngàn",
        weather: {
          status: isWeatherUnavailable ? "unavailable" : "ok",
          temp_c: isWeatherUnavailable ? null : 21,
          condition_vi: isWeatherUnavailable ? "Không có dự báo thời tiết" : "Nắng đẹp, mây nhẹ",
          humidity_pct: isWeatherUnavailable ? null : 70,
          precipitation_mm_3h: isWeatherUnavailable ? null : 0,
          source: "Open-Meteo",
          verified_at: isWeatherUnavailable ? null : "01/11/2026",
          error_detail: isWeatherUnavailable ? "Dịch vụ thời tiết không phản hồi (timeout)" : null,
          next_action_vi: isWeatherUnavailable
            ? "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
            : null
        },
        slots: day2Slots
      },
      {
        day_number: 3,
        date: "2026-11-17",
        theme_vi: "Kỷ niệm Đà Lạt & quà tặng lưu niệm",
        weather: {
          status: isWeatherUnavailable ? "unavailable" : "ok",
          temp_c: isWeatherUnavailable ? null : 20,
          condition_vi: isWeatherUnavailable ? "Không có dự báo thời tiết" : "Nắng ráo, sương sớm",
          humidity_pct: isWeatherUnavailable ? null : 75,
          precipitation_mm_3h: isWeatherUnavailable ? null : 0,
          source: "Open-Meteo",
          verified_at: isWeatherUnavailable ? null : "01/11/2026",
          error_detail: isWeatherUnavailable ? "Dịch vụ thời tiết không phản hồi (timeout)" : null,
          next_action_vi: isWeatherUnavailable
            ? "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
            : null
        },
        slots: day3Slots
      }
    ],
    validation_status,
    is_valid,
    planner_rounds_used,
    max_rounds_limit,
    max_rounds_exhausted,
    violations,
    summary: {
      total_cost_vnd: knownTotalCost,
      has_incomplete_budget: isNullPrices,
      budget_limit_vnd: 2000000,
      total_activity_minutes: { 1: 360, 2: 330, 3: 180 },
      total_walking_distance_m: { 1: isRouteUnknown ? 0 : 7800, 2: isRouteUnknown ? 0 : 15000, 3: 3500 },
      unverified_walking_legs: isRouteUnknown ? 3 : 0
    },
    routing_notice: {
      status: isRouteUnknown ? "unavailable" : "ok",
      source: "openrouteservice",
      verified_at: isRouteUnknown ? null : "01/11/2026",
      message_vi: isRouteUnknown ? "Khoảng cách/tuyến đường chưa xác minh" : null,
      next_action_vi: isRouteUnknown
        ? "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy"
        : null
    }
  };
}

function buildNhaTrangBundle(scenario: ItineraryScenarioId): ItineraryBundleContract {
  const isViolations = scenario === "violations";
  const isNullPrices = scenario === "null_prices";
  const isRouteUnknown = scenario === "route_unknown";
  const isWeatherUnavailable = scenario === "weather_unavailable";
  const isMaxRoundsExhausted = scenario === "max_rounds_exhausted";

  const validation_status =
    scenario === "valid" ? "valid" : scenario === "null_prices" ? "warning" : "invalid";
  const is_valid = scenario === "valid";
  const planner_rounds_used = isMaxRoundsExhausted ? 4 : isViolations ? 2 : 1;
  const max_rounds_limit = 4;
  const max_rounds_exhausted = isMaxRoundsExhausted;

  const day1Slots = [
    {
      slot_id: "slot-nt-1-1",
      poi_id: "nha-trang:poi:001", // Tháp Bà Ponagar
      destination_id: "nha-trang" as DestinationId,
      start_time: isViolations ? "05:30" : "08:00",
      end_time: isViolations ? "07:00" : "09:30",
      travel_minutes_from_prev: 0,
      walking_distance_m_from_prev: 0,
      travel_mode: "car" as const,
      route_status: "verified" as const,
      route_source: "openrouteservice",
      route_verified_at: "01/11/2026",
      cost_vnd: 30000,
      cost_source: "https://en.wikipedia.org/wiki/Po_Nagar",
      price_status: "verified" as const,
      is_outdoor: true,
      opening_hours: "Mo-Su 07:00-17:30",
      opening_hours_status: "verified" as const,
      note: "Tham quan quần thể tháp Chăm và ngắm cửa biển xóm Bóng"
    },
    {
      slot_id: "slot-nt-1-2",
      poi_id: "nha-trang:poi:009", // Chùa Long Sơn (verified free)
      destination_id: "nha-trang" as DestinationId,
      start_time: isViolations ? "07:05" : "10:00",
      end_time: isViolations ? "08:30" : "11:15",
      travel_minutes_from_prev: isRouteUnknown ? 20 : 15,
      walking_distance_m_from_prev: isRouteUnknown ? null : 3500,
      travel_mode: "car" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 0,
      cost_source: "https://vi.wikipedia.org/wiki/Ch%C3%B9a_Long_S%C6%A1n",
      price_status: "verified" as const,
      is_outdoor: false,
      opening_hours: "Mo-Su 06:00-19:00",
      opening_hours_status: "verified" as const,
      note: "Leo đồi viếng tượng Kim Thân Phật Tổ (Miễn phí vào cổng)"
    },
    {
      slot_id: "slot-nt-1-3",
      poi_id: "nha-trang:poi:021", // Nem nướng Đặng Văn Quyên
      destination_id: "nha-trang" as DestinationId,
      start_time: isViolations ? "08:15" : "11:45",
      end_time: "13:00",
      travel_minutes_from_prev: isRouteUnknown ? 15 : 10,
      walking_distance_m_from_prev: isRouteUnknown ? null : 1200,
      travel_mode: "motorcycle" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: isNullPrices ? null : 55000,
      cost_source: isNullPrices ? null : "data/destinations/nha-trang/pois.yaml",
      price_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      is_outdoor: false,
      opening_hours: isNullPrices ? null : "Mo-Su 10:00-21:30",
      opening_hours_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      note: isNullPrices ? "Giá suất nem nướng chưa được xác minh trên hệ thống" : "Thưởng thức đặc sản nem nướng Nha Trang"
    },
    {
      slot_id: "slot-nt-1-4",
      poi_id: "nha-trang:poi:002", // Viện Hải dương học
      destination_id: "nha-trang" as DestinationId,
      start_time: "14:00",
      end_time: isMaxRoundsExhausted ? "18:00" : "16:30",
      travel_minutes_from_prev: isRouteUnknown ? 25 : 18,
      walking_distance_m_from_prev: isRouteUnknown ? null : 5600,
      travel_mode: "car" as const,
      route_status: isRouteUnknown ? ("unverified" as const) : ("verified" as const),
      route_source: isRouteUnknown ? null : "openrouteservice",
      route_verified_at: isRouteUnknown ? null : "01/11/2026",
      cost_vnd: 40000,
      cost_source: "https://vi.wikipedia.org/wiki/Vi%E1%BB%87n_H%E1%BA%A3i_d%C6%B0%C6%A1ng_h%E1%BB%8Dc",
      price_status: "verified" as const,
      is_outdoor: false,
      opening_hours: "Mo-Su 06:00-18:00",
      opening_hours_status: "verified" as const,
      note: "Tham quan bảo tàng sinh vật biển và bể nuôi ngoài trời"
    }
  ];

  const day2Slots = [
    {
      slot_id: "slot-nt-2-1",
      poi_id: "nha-trang:poi:003", // VinWonders Nha Trang
      destination_id: "nha-trang" as DestinationId,
      start_time: "09:30",
      end_time: "17:30",
      travel_minutes_from_prev: 0,
      walking_distance_m_from_prev: 0,
      travel_mode: "car" as const,
      route_status: "verified" as const,
      route_source: "openrouteservice",
      route_verified_at: "01/11/2026",
      cost_vnd: isNullPrices ? null : 800000,
      cost_source: isNullPrices ? null : "https://en.wikivoyage.org/wiki/Nha_Trang",
      price_status: isNullPrices ? ("unverified" as const) : ("verified" as const),
      is_outdoor: true,
      opening_hours: "Mo-Su 09:00-20:00",
      opening_hours_status: "verified" as const,
      note: "Khu vui chơi giải trí trên đảo Hòn Tre"
    }
  ];

  const violations = [];
  if (isViolations) {
    violations.push(
      {
        rule: "outside_opening_hours",
        severity: "error" as const,
        slot_ref: "slot-nt-1-1",
        message: "Thời gian ghé thăm (05:30) nằm ngoài giờ mở cửa của Tháp Bà Ponagar (07:00 - 17:30).",
        suggestion: "Dời giờ bắt đầu sau 07:00 để điểm tham quan mở cửa."
      },
      {
        rule: "insufficient_travel_time",
        severity: "error" as const,
        slot_ref: "slot-nt-1-2",
        message: "Thời gian di chuyển giữa Tháp Bà và Chùa Long Sơn chỉ có 5 phút (cần ít nhất 15 phút).",
        suggestion: "Tăng khoảng cách thời gian giữa hai điểm đến ít nhất 15 phút."
      }
    );
  }

  if (isNullPrices) {
    violations.push({
      rule: "budget_incomplete",
      severity: "warning" as const,
      slot_ref: "slot-nt-1-3",
      message: "Dự toán chưa đầy đủ (có khoản chi chưa xác minh giá tại quán Nem nướng Đặng Văn Quyên).",
      suggestion: "Cập nhật giá từ menu quán hoặc chuẩn bị sẵn tiền mặt dự phòng."
    });
  }

  if (isRouteUnknown) {
    violations.push({
      rule: "walking_distance_unverified",
      severity: "warning" as const,
      slot_ref: "slot-nt-1-2",
      message: "Khoảng cách và thời gian di chuyển chưa được xác minh từ dịch vụ bản đồ.",
      suggestion: "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy."
    });
  }

  if (isMaxRoundsExhausted) {
    violations.push({
      rule: "pace_time_exceeded",
      severity: "error" as const,
      slot_ref: null,
      message: "Tổng thời gian hoạt động Ngày 1 vượt quá hạn mức quy định (Pace relaxed ≤ 6 giờ).",
      suggestion: "Bớt 1 điểm tham quan hoặc rút ngắn thời gian ghé thăm."
    });
  }

  const knownTotalCost = isNullPrices ? 70000 : 925000;

  return {
    trip_id: "trip-nt-2026-demo",
    destination_id: "nha-trang",
    title_vi: "Lịch trình thiên đường biển Nha Trang",
    days: [
      {
        day_number: 1,
        date: "2026-11-15",
        theme_vi: "Di sản Chăm Pa & đại dương kỳ thú",
        weather: {
          status: isWeatherUnavailable ? "unavailable" : "ok",
          temp_c: isWeatherUnavailable ? null : 29,
          condition_vi: isWeatherUnavailable ? "Không có dự báo thời tiết" : "Nắng ấm, gió biển nhẹ",
          humidity_pct: isWeatherUnavailable ? null : 75,
          precipitation_mm_3h: isWeatherUnavailable ? null : 0,
          source: "Open-Meteo",
          verified_at: isWeatherUnavailable ? null : "01/11/2026",
          error_detail: isWeatherUnavailable ? "Dịch vụ thời tiết không phản hồi (timeout)" : null,
          next_action_vi: isWeatherUnavailable
            ? "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
            : null
        },
        slots: day1Slots
      },
      {
        day_number: 2,
        date: "2026-11-16",
        theme_vi: "Vui chơi giải trí đảo Hòn Tre",
        weather: {
          status: isWeatherUnavailable ? "unavailable" : "ok",
          temp_c: isWeatherUnavailable ? null : 30,
          condition_vi: isWeatherUnavailable ? "Không có dự báo thời tiết" : "Nắng rực rỡ",
          humidity_pct: isWeatherUnavailable ? null : 72,
          precipitation_mm_3h: isWeatherUnavailable ? null : 0,
          source: "Open-Meteo",
          verified_at: isWeatherUnavailable ? null : "01/11/2026",
          error_detail: isWeatherUnavailable ? "Dịch vụ thời tiết không phản hồi (timeout)" : null,
          next_action_vi: isWeatherUnavailable
            ? "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
            : null
        },
        slots: day2Slots
      }
    ],
    validation_status,
    is_valid,
    planner_rounds_used,
    max_rounds_limit,
    max_rounds_exhausted,
    violations,
    summary: {
      total_cost_vnd: knownTotalCost,
      has_incomplete_budget: isNullPrices,
      budget_limit_vnd: 3000000,
      total_activity_minutes: { 1: 345, 2: 480 },
      total_walking_distance_m: { 1: isRouteUnknown ? 0 : 10300, 2: 2000 },
      unverified_walking_legs: isRouteUnknown ? 2 : 0
    },
    routing_notice: {
      status: isRouteUnknown ? "unavailable" : "ok",
      source: "openrouteservice",
      verified_at: isRouteUnknown ? null : "01/11/2026",
      message_vi: isRouteUnknown ? "Khoảng cách/tuyến đường chưa xác minh" : null,
      next_action_vi: isRouteUnknown
        ? "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy"
        : null
    }
  };
}
