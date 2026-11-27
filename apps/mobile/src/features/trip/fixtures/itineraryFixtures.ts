import type {
  DayPlanContract,
  DestinationId,
  ItineraryBundleContract,
  ItineraryResponse,
  ItineraryScenarioId,
  RuleSeverity,
  SlotContract,
  ValidationStatus,
  ViolationContract
} from "../models/itineraryContracts";

export const ITINERARY_FIXTURES: Record<string, Record<ItineraryScenarioId, ItineraryResponse>> = {
  "da-lat": {
    valid: {
      trip_id: "7a8b9c0d-1e2f-4a5b-8c9d-0e1f2a3b4c5d",
      run_id: "run-valid-da-lat-001",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      validation_status: "valid",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "available",
        "2026-11-16": "available",
        "2026-11-17": "available"
      },
      itinerary: {
        destination_id: "da-lat",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "slot-day1-1",
                poi_id: "da-lat:poi:001",
                poi_name: "Thác Datanla",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 120000,
                cost_source: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Khu du lịch thác nước kết hợp máng trượt xuyên rừng thông."
              },
              {
                slot_id: "slot-day1-2",
                poi_id: "da-lat:poi:002",
                poi_name: "Ga Đà Lạt",
                destination_id: "da-lat",
                start_time: "11:00:00",
                end_time: "12:15:00",
                travel_minutes_from_prev: 18,
                walking_distance_m_from_prev: 1400,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Nhà ga cổ kính kiến trúc Pháp biểu tượng của Đà Lạt."
              },
              {
                slot_id: "slot-day1-3",
                poi_id: "da-lat:poi:003",
                poi_name: "Dinh III Bảo Đại",
                destination_id: "da-lat",
                start_time: "14:00:00",
                end_time: "16:00:00",
                travel_minutes_from_prev: 15,
                walking_distance_m_from_prev: 1100,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 30000,
                cost_source: "data/destinations/da-lat/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:00-17:30",
                opening_hours_status: "verified",
                note: "Biệt điện mùa hè của vị hoàng đế cuối cùng."
              }
            ]
          },
          {
            day_number: 2,
            date: "2026-11-16",
            slots: [
              {
                slot_id: "slot-day2-1",
                poi_id: "da-lat:poi:004",
                poi_name: "Hồ Tuyền Lâm",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/da-lat/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: null,
                opening_hours_status: "verified",
                note: "Hồ nước ngọt thơ mộng bao quanh bởi rừng thông."
              },
              {
                slot_id: "slot-day2-2",
                poi_id: "da-lat:poi:005",
                poi_name: "Hồ Than Thở",
                destination_id: "da-lat",
                start_time: "11:00:00",
                end_time: "12:30:00",
                travel_minutes_from_prev: 10,
                walking_distance_m_from_prev: 800,
                travel_mode: "foot-walking",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/da-lat/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: null,
                opening_hours_status: "verified",
                note: "Thắng cảnh nổi tiếng gắn liền với những câu chuyện tình lãng mạn."
              }
            ]
          },
          {
            day_number: 3,
            date: "2026-11-17",
            slots: [
              {
                slot_id: "slot-day3-1",
                poi_id: "da-lat:poi:007",
                poi_name: "Chùa Linh Phước",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/da-lat/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 08:00-17:00",
                opening_hours_status: "verified",
                note: "Chùa ve chai độc đáo với kiến trúc khảm sành tinh xảo."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "valid",
        violations: [],
        summary: {
          total_cost_vnd: 250000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 315, "2": 210, "3": 120 },
          total_walking_distance_m: { "1": 2500, "2": 800, "3": 0 },
          unverified_walking_legs: 0
        }
      }
    },
    violations: {
      trip_id: "8b9c0d1e-2f3a-4b5c-9d0e-1f2a3b4c5d6e",
      run_id: "run-violations-da-lat-002",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      validation_status: "invalid",
      planner_rounds: 3,
      weather_status: {
        "2026-11-15": "available",
        "2026-11-16": "available",
        "2026-11-17": "available"
      },
      itinerary: {
        destination_id: "da-lat",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "slot-day1-1",
                poi_id: "da-lat:poi:001",
                poi_name: "Thác Datanla",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "11:00:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 120000,
                cost_source: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Tham quan thác Datanla."
              },
              {
                slot_id: "slot-day1-2",
                poi_id: "da-lat:poi:002",
                poi_name: "Ga Đà Lạt",
                destination_id: "da-lat",
                start_time: "11:30:00",
                end_time: "14:00:00",
                travel_minutes_from_prev: 25,
                walking_distance_m_from_prev: 2100,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Ga Đà Lạt."
              },
              {
                slot_id: "slot-day1-3",
                poi_id: "da-lat:poi:003",
                poi_name: "Dinh III Bảo Đại",
                destination_id: "da-lat",
                start_time: "18:00:00",
                end_time: "20:00:00",
                travel_minutes_from_prev: 20,
                walking_distance_m_from_prev: 1500,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 30000,
                cost_source: "data/destinations/da-lat/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:00-17:30",
                opening_hours_status: "verified",
                note: "Dinh III đóng cửa lúc 17:30."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: false,
        status: "invalid",
        violations: [
          {
            rule: "outside_opening_hours",
            severity: "error",
            slot_ref: "slot-day1-3",
            message: "Điểm tham quan Dinh III Bảo Đại đóng cửa lúc 17:30 (khung giờ xếp 18:00 - 20:00).",
            suggestion: "Chuyển điểm tham quan này sang buổi sáng hoặc đầu buổi chiều."
          },
          {
            rule: "insufficient_travel_time",
            severity: "warning",
            slot_ref: "slot-day1-2",
            message: "Thời gian di chuyển và tham quan liên tục vượt quá nhịp độ đề xuất.",
            suggestion: "Thêm khoảng nghỉ ngơi giữa các chặng hoặc giảm bớt 1 hoạt động."
          }
        ],
        summary: {
          total_cost_vnd: 150000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 390 },
          total_walking_distance_m: { "1": 3600 },
          unverified_walking_legs: 0
        }
      }
    },
    null_prices: {
      trip_id: "9c0d1e2f-3a4b-5c6d-0e1f-2a3b4c5d6e7f",
      run_id: "run-nullprices-da-lat-003",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "available",
        "2026-11-16": "available"
      },
      itinerary: {
        destination_id: "da-lat",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "slot-day1-1",
                poi_id: "da-lat:poi:001",
                poi_name: "Thác Datanla",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: null,
                cost_source: null,
                price_status: "unverified",
                is_outdoor: true,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Giá vé chưa xác minh tại thời điểm lập lịch."
              },
              {
                slot_id: "slot-day1-2",
                poi_id: "da-lat:poi:002",
                poi_name: "Ga Đà Lạt",
                destination_id: "da-lat",
                start_time: "11:00:00",
                end_time: "12:30:00",
                travel_minutes_from_prev: 18,
                walking_distance_m_from_prev: 1400,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Ga Đà Lạt miễn phí vé vào."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "warning",
        violations: [
          {
            rule: "budget_incomplete",
            severity: "warning",
            slot_ref: "slot-day1-1",
            message: "Một số điểm tham quan chưa xác minh giá vé thực tế.",
            suggestion: "Chuẩn bị thêm ngân sách dự phòng khi đến điểm tham quan."
          }
        ],
        summary: {
          total_cost_vnd: 0,
          has_incomplete_budget: true,
          total_activity_minutes: { "1": 210 },
          total_walking_distance_m: { "1": 1400 },
          unverified_walking_legs: 0
        }
      }
    },
    route_unknown: {
      trip_id: "0d1e2f3a-4b5c-6d7e-1f2a-3b4c5d6e7f8a",
      run_id: "run-routeunknown-da-lat-004",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "available",
        "2026-11-16": "available"
      },
      itinerary: {
        destination_id: "da-lat",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "slot-day1-1",
                poi_id: "da-lat:poi:001",
                poi_name: "Thác Datanla",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 120000,
                cost_source: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Thác Datanla."
              },
              {
                slot_id: "slot-day1-2",
                poi_id: "da-lat:poi:002",
                poi_name: "Ga Đà Lạt",
                destination_id: "da-lat",
                start_time: "11:30:00",
                end_time: "13:00:00",
                travel_minutes_from_prev: null,
                walking_distance_m_from_prev: null,
                travel_mode: null,
                travel_status: "unverified",
                cost_vnd: 0,
                cost_source: "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Không thể tính thời gian di chuyển từ chặng trước."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "warning",
        violations: [
          {
            rule: "travel_time_unverified",
            severity: "warning",
            slot_ref: "slot-day1-2",
            message: "Hệ thống định tuyến chưa thể xác minh khoảng cách và thời gian cho chặng này.",
            suggestion: "Kiểm tra lộ trình trên bản đồ giao thông thực tế trước khi xuất phát."
          }
        ],
        summary: {
          total_cost_vnd: 120000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 210 },
          total_walking_distance_m: { "1": 0 },
          unverified_walking_legs: 1
        }
      }
    },
    weather_unavailable: {
      trip_id: "1e2f3a4b-5c6d-7e8f-2a3b-4c5d6e7f8a9b",
      run_id: "run-weatherunavail-da-lat-005",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "unavailable",
        "2026-11-16": "available",
        "2026-11-17": "available"
      },
      itinerary: {
        destination_id: "da-lat",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "slot-day1-1",
                poi_id: "da-lat:poi:001",
                poi_name: "Thác Datanla",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 120000,
                cost_source: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Thác Datanla."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "warning",
        violations: [
          {
            rule: "weather_unavailable",
            severity: "warning",
            slot_ref: null,
            message: "Dịch vụ thời tiết không phản hồi cho ngày 2026-11-15.",
            suggestion: "Tham khảo dự báo thời tiết địa phương và mang theo áo mưa/ô dự phòng."
          }
        ],
        summary: {
          total_cost_vnd: 120000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 120 },
          total_walking_distance_m: { "1": 0 },
          unverified_walking_legs: 0
        }
      }
    },
    max_rounds_exhausted: {
      trip_id: "2f3a4b5c-6d7e-8f9a-3b4c-5d6e7f8a9b0c",
      run_id: "run-exhausted-da-lat-006",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 4,
      weather_status: {
        "2026-11-15": "available",
        "2026-11-16": "available"
      },
      itinerary: {
        destination_id: "da-lat",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "slot-day1-1",
                poi_id: "da-lat:poi:001",
                poi_name: "Thác Datanla",
                destination_id: "da-lat",
                start_time: "08:30:00",
                end_time: "11:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 120000,
                cost_source: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 07:30-17:00",
                opening_hours_status: "verified",
                note: "Thác Datanla."
              },
              {
                slot_id: "slot-day1-2",
                poi_id: "da-lat:poi:003",
                poi_name: "Dinh III Bảo Đại",
                destination_id: "da-lat",
                start_time: "18:00:00",
                end_time: "20:00:00",
                travel_minutes_from_prev: 35,
                walking_distance_m_from_prev: 2800,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 30000,
                cost_source: "data/destinations/da-lat/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 07:00-17:30",
                opening_hours_status: "verified",
                note: "Vẫn còn xung đột giờ mở cửa sau 4 vòng điều chỉnh."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: false,
        status: "warning",
        violations: [
          {
            rule: "outside_opening_hours",
            severity: "warning",
            slot_ref: "slot-day1-2",
            message: "Planner đã chạy tối đa 4 vòng nhưng vẫn còn xung đột giờ mở cửa tại Dinh III Bảo Đại.",
            suggestion: "Bạn có thể tự chỉnh sửa lịch trình hoặc tạo lại với sở thích khác."
          }
        ],
        summary: {
          total_cost_vnd: 150000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 300 },
          total_walking_distance_m: { "1": 2800 },
          unverified_walking_legs: 0
        }
      }
    }
  },
  "nha-trang": {
    valid: {
      trip_id: "3a4b5c6d-7e8f-9a0b-4c5d-6e7f8a9b0c1d",
      run_id: "run-valid-nha-trang-001",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "nha-trang",
      version: 2,
      status: "planned",
      validation_status: "valid",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "available",
        "2026-11-16": "available",
        "2026-11-17": "available"
      },
      itinerary: {
        destination_id: "nha-trang",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "nt-slot-day1-1",
                poi_id: "nha-trang:poi:002",
                poi_name: "Viện Hải dương học Nha Trang",
                destination_id: "nha-trang",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 40000,
                cost_source: "https://vi.wikipedia.org/wiki/Vi%E1%BB%87n_H%E1%BA%A3i_d%C6%B0%C6%A1ng_h%E1%BB%8Dc",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Khám phá hơn 20.000 mẫu vật sinh vật biển và bộ xương cá voi."
              },
              {
                slot_id: "nt-slot-day1-2",
                poi_id: "nha-trang:poi:009",
                poi_name: "Chùa Long Sơn",
                destination_id: "nha-trang",
                start_time: "11:00:00",
                end_time: "12:30:00",
                travel_minutes_from_prev: 16,
                walking_distance_m_from_prev: 1200,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "https://vi.wikipedia.org/wiki/Ch%C3%B9a_Long_S%C6%A1n_%28Nha_Trang%29",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Chiêm bái tượng Kim Thân Phật Tổ trên đỉnh đồi Trại Thủy."
              },
              {
                slot_id: "nt-slot-day1-3",
                poi_id: "nha-trang:poi:010",
                poi_name: "Tháp Trầm Hương",
                destination_id: "nha-trang",
                start_time: "15:00:00",
                end_time: "16:30:00",
                travel_minutes_from_prev: 12,
                walking_distance_m_from_prev: 900,
                travel_mode: "foot-walking",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 06:00-22:00",
                opening_hours_status: "verified",
                note: "Điểm check-in biểu tượng bên quảng trường biển Nha Trang."
              }
            ]
          },
          {
            day_number: 2,
            date: "2026-11-16",
            slots: [
              {
                slot_id: "nt-slot-day2-1",
                poi_id: "nha-trang:poi:001",
                poi_name: "Tháp Bà Ponagar",
                destination_id: "nha-trang",
                start_time: "08:00:00",
                end_time: "10:00:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: null,
                cost_source: null,
                price_status: "unverified",
                is_outdoor: true,
                opening_hours: null,
                opening_hours_status: "unverified",
                note: "Quần thể đền tháp Chăm Pa cổ kính nhìn ra sông Cái."
              },
              {
                slot_id: "nt-slot-day2-2",
                poi_id: "nha-trang:poi:005",
                poi_name: "Hòn Chồng",
                destination_id: "nha-trang",
                start_time: "10:30:00",
                end_time: "12:00:00",
                travel_minutes_from_prev: 10,
                walking_distance_m_from_prev: 850,
                travel_mode: "foot-walking",
                travel_status: "verified",
                cost_vnd: null,
                cost_source: null,
                price_status: "unverified",
                is_outdoor: true,
                opening_hours: null,
                opening_hours_status: "unverified",
                note: "Quần thể đá tự nhiên ven biển nổi tiếng tại Nha Trang."
              }
            ]
          },
          {
            day_number: 3,
            date: "2026-11-17",
            slots: [
              {
                slot_id: "nt-slot-day3-1",
                poi_id: "nha-trang:poi:011",
                poi_name: "Bãi biển Trần Phú — bãi biển Nha Trang",
                destination_id: "nha-trang",
                start_time: "07:30:00",
                end_time: "09:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "foot-walking",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: null,
                opening_hours_status: "unverified",
                note: "Dạo bộ đón bình minh trên bãi biển trung tâm."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "valid",
        violations: [],
        summary: {
          total_cost_vnd: 40000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 300, "2": 210, "3": 120 },
          total_walking_distance_m: { "1": 2100, "2": 850, "3": 0 },
          unverified_walking_legs: 0
        }
      }
    },
    violations: {
      trip_id: "4b5c6d7e-8f9a-0b1c-5d6e-7f8a9b0c1d2e",
      run_id: "run-violations-nha-trang-002",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "nha-trang",
      version: 2,
      status: "planned",
      validation_status: "invalid",
      planner_rounds: 3,
      weather_status: {
        "2026-11-15": "available"
      },
      itinerary: {
        destination_id: "nha-trang",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "nt-slot-day1-1",
                poi_id: "nha-trang:poi:002",
                poi_name: "Viện Hải dương học Nha Trang",
                destination_id: "nha-trang",
                start_time: "08:30:00",
                end_time: "11:00:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 40000,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Tham quan Viện Hải dương học."
              },
              {
                slot_id: "nt-slot-day1-2",
                poi_id: "nha-trang:poi:009",
                poi_name: "Chùa Long Sơn",
                destination_id: "nha-trang",
                start_time: "19:00:00",
                end_time: "20:30:00",
                travel_minutes_from_prev: 20,
                walking_distance_m_from_prev: 1500,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Chùa Long Sơn đóng cửa lúc 18:00."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: false,
        status: "invalid",
        violations: [
          {
            rule: "outside_opening_hours",
            severity: "error",
            slot_ref: "nt-slot-day1-2",
            message: "Chùa Long Sơn đóng cửa lúc 18:00 (khung giờ xếp 19:00 - 20:30).",
            suggestion: "Chuyển lịch tham quan Chùa Long Sơn sang buổi sáng."
          }
        ],
        summary: {
          total_cost_vnd: 40000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 240 },
          total_walking_distance_m: { "1": 1500 },
          unverified_walking_legs: 0
        }
      }
    },
    null_prices: {
      trip_id: "5c6d7e8f-9a0b-1c2d-6e7f-8a9b0c1d2e3f",
      run_id: "run-nullprices-nha-trang-003",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "nha-trang",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "available"
      },
      itinerary: {
        destination_id: "nha-trang",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "nt-slot-day1-1",
                poi_id: "nha-trang:poi:001",
                poi_name: "Tháp Bà Ponagar",
                destination_id: "nha-trang",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: null,
                cost_source: null,
                price_status: "unverified",
                is_outdoor: true,
                opening_hours: null,
                opening_hours_status: "unverified",
                note: "Giá vé và giờ mở cửa chưa được xác minh."
              },
              {
                slot_id: "nt-slot-day1-2",
                poi_id: "nha-trang:poi:009",
                poi_name: "Chùa Long Sơn",
                destination_id: "nha-trang",
                start_time: "11:00:00",
                end_time: "12:30:00",
                travel_minutes_from_prev: 14,
                walking_distance_m_from_prev: 1100,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Miễn phí vé vào."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "warning",
        violations: [
          {
            rule: "budget_incomplete",
            severity: "warning",
            slot_ref: "nt-slot-day1-1",
            message: "Một số điểm tham quan tại Nha Trang chưa xác minh giá vé thực tế.",
            suggestion: "Chuẩn bị thêm ngân sách dự phòng khi tham quan."
          }
        ],
        summary: {
          total_cost_vnd: 0,
          has_incomplete_budget: true,
          total_activity_minutes: { "1": 210 },
          total_walking_distance_m: { "1": 1100 },
          unverified_walking_legs: 0
        }
      }
    },
    route_unknown: {
      trip_id: "6d7e8f9a-0b1c-2d3e-7f8a-9b0c1d2e3f4a",
      run_id: "run-routeunknown-nha-trang-004",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "nha-trang",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "available"
      },
      itinerary: {
        destination_id: "nha-trang",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "nt-slot-day1-1",
                poi_id: "nha-trang:poi:002",
                poi_name: "Viện Hải dương học Nha Trang",
                destination_id: "nha-trang",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 40000,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Viện Hải dương học."
              },
              {
                slot_id: "nt-slot-day1-2",
                poi_id: "nha-trang:poi:003",
                poi_name: "VinWonders Nha Trang",
                destination_id: "nha-trang",
                start_time: "11:30:00",
                end_time: "15:00:00",
                travel_minutes_from_prev: null,
                walking_distance_m_from_prev: null,
                travel_mode: null,
                travel_status: "unverified",
                cost_vnd: null,
                cost_source: null,
                price_status: "unverified",
                is_outdoor: true,
                opening_hours: "Mo-Su 09:00-20:00",
                opening_hours_status: "verified",
                note: "Chưa xác minh thời gian di chuyển sang đảo."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "warning",
        violations: [
          {
            rule: "travel_time_unverified",
            severity: "warning",
            slot_ref: "nt-slot-day1-2",
            message: "Hệ thống định tuyến chưa thể xác minh khoảng cách và thời gian cho chặng này.",
            suggestion: "Kiểm tra lộ trình cáp treo hoặc phà thực tế trước khi xuất phát."
          }
        ],
        summary: {
          total_cost_vnd: 40000,
          has_incomplete_budget: true,
          total_activity_minutes: { "1": 330 },
          total_walking_distance_m: { "1": 0 },
          unverified_walking_legs: 1
        }
      }
    },
    weather_unavailable: {
      trip_id: "7e8f9a0b-1c2d-3e4f-8a9b-0c1d2e3f4a5b",
      run_id: "run-weatherunavail-nha-trang-005",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "nha-trang",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 2,
      weather_status: {
        "2026-11-15": "unavailable"
      },
      itinerary: {
        destination_id: "nha-trang",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "nt-slot-day1-1",
                poi_id: "nha-trang:poi:002",
                poi_name: "Viện Hải dương học Nha Trang",
                destination_id: "nha-trang",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 40000,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Ưu tiên tham quan không gian trong nhà khi chưa có dự báo thời tiết."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: true,
        status: "warning",
        violations: [
          {
            rule: "weather_unavailable",
            severity: "warning",
            slot_ref: null,
            message: "Dịch vụ thời tiết không phản hồi cho ngày 2026-11-15 tại Nha Trang.",
            suggestion: "Ưu tiên các điểm tham quan trong nhà hoặc kiểm tra dự báo địa phương."
          }
        ],
        summary: {
          total_cost_vnd: 40000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 120 },
          total_walking_distance_m: { "1": 0 },
          unverified_walking_legs: 0
        }
      }
    },
    max_rounds_exhausted: {
      trip_id: "8f9a0b1c-2d3e-4f5a-9b0c-1d2e3f4a5b6c",
      run_id: "run-exhausted-nha-trang-006",
      review_round: 0,
      review_complete: false,
      requires_user_attention: true,
      has_high_findings: false,
      destination_id: "nha-trang",
      version: 2,
      status: "planned",
      validation_status: "warning",
      planner_rounds: 4,
      weather_status: {
        "2026-11-15": "available"
      },
      itinerary: {
        destination_id: "nha-trang",
        days: [
          {
            day_number: 1,
            date: "2026-11-15",
            slots: [
              {
                slot_id: "nt-slot-day1-1",
                poi_id: "nha-trang:poi:002",
                poi_name: "Viện Hải dương học Nha Trang",
                destination_id: "nha-trang",
                start_time: "08:30:00",
                end_time: "10:30:00",
                travel_minutes_from_prev: 0,
                walking_distance_m_from_prev: 0,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 40000,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: false,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Viện Hải dương học."
              },
              {
                slot_id: "nt-slot-day1-2",
                poi_id: "nha-trang:poi:009",
                poi_name: "Chùa Long Sơn",
                destination_id: "nha-trang",
                start_time: "18:30:00",
                end_time: "20:00:00",
                travel_minutes_from_prev: 18,
                walking_distance_m_from_prev: 1300,
                travel_mode: "driving-car",
                travel_status: "verified",
                cost_vnd: 0,
                cost_source: "data/destinations/nha-trang/pois.yaml",
                price_status: "verified",
                is_outdoor: true,
                opening_hours: "Mo-Su 06:00-18:00",
                opening_hours_status: "verified",
                note: "Vẫn còn xung đột giờ mở cửa sau 4 vòng điều chỉnh."
              }
            ]
          }
        ]
      },
      validation: {
        is_valid: false,
        status: "warning",
        violations: [
          {
            rule: "outside_opening_hours",
            severity: "warning",
            slot_ref: "nt-slot-day1-2",
            message: "Planner đã chạy tối đa 4 vòng nhưng vẫn còn xung đột giờ mở cửa tại Chùa Long Sơn.",
            suggestion: "Bạn có thể điều chỉnh lại thời gian tham quan."
          }
        ],
        summary: {
          total_cost_vnd: 40000,
          has_incomplete_budget: false,
          total_activity_minutes: { "1": 210 },
          total_walking_distance_m: { "1": 1300 },
          unverified_walking_legs: 0
        }
      }
    }
  }
};

export function getItineraryFixture(
  scenario: ItineraryScenarioId = "valid",
  destinationId: string = "da-lat"
): ItineraryResponse {
  const destFixtures = ITINERARY_FIXTURES[destinationId] ?? ITINERARY_FIXTURES["da-lat"];
  return destFixtures[scenario] ?? destFixtures.valid;
}

export function getScenarioBundle(
  destinationId: DestinationId | string = "da-lat",
  scenario: ItineraryScenarioId = "valid"
): ItineraryBundleContract {
  const fixture = getItineraryFixture(scenario, destinationId);
  const destId: DestinationId = destinationId === "nha-trang" ? "nha-trang" : "da-lat";
  const days: DayPlanContract[] = (fixture.itinerary?.days || []).map((d) => {
    const isWeatherAvailable = fixture.weather_status?.[d.date] === "available";
    return {
      day_number: d.day_number,
      date: d.date,
      theme_vi: `Ngày ${d.day_number}`,
      weather: {
        status: isWeatherAvailable ? "ok" : "unavailable",
        temp_c: null,
        condition_vi: isWeatherAvailable
          ? "Dự báo thời tiết khả dụng"
          : "Không có dự báo thời tiết",
        humidity_pct: null,
        precipitation_mm_3h: null,
        source: "Open-Meteo",
        verified_at: null,
        error_detail: isWeatherAvailable ? null : "Không nhận được phản hồi từ Open-Meteo",
        next_action_vi: isWeatherAvailable
          ? null
          : "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
      },
      slots: (d.slots || []).map((s): SlotContract => ({
      slot_role: s.slot_role ?? null,
      slot_id: s.slot_id,
      poi_id: s.poi_id,
      destination_id: destId,
      start_time: s.start_time.slice(0, 5),
      end_time: s.end_time.slice(0, 5),
      travel_minutes_from_prev: s.travel_minutes_from_prev ?? null,
      walking_distance_m_from_prev: s.walking_distance_m_from_prev ?? null,
      travel_mode: s.travel_mode === "foot-walking" ? "walking" : "car",
      route_status: s.travel_status === "unverified" ? "unverified" : "verified",
      route_source: "openrouteservice",
      route_verified_at: null,
      cost_vnd: s.cost_vnd ?? null,
      cost_source: s.cost_source ?? null,
      price_status: s.price_status === "unverified" || s.cost_vnd == null ? "unverified" : "verified",
      is_outdoor: s.is_outdoor ?? true,
      opening_hours: s.opening_hours ?? null,
      opening_hours_status: s.opening_hours_status === "unverified" || s.opening_hours == null ? "unverified" : "verified",
      note: s.note ?? null
    }))
    };
  });

  const violations: ViolationContract[] = (fixture.validation?.violations || []).map((v) => ({
    rule: v.rule,
    severity: (v.severity === "error" ? "error" : "warning") as RuleSeverity,
    slot_ref: v.slot_ref ?? null,
    message: v.message,
    suggestion: v.suggestion ?? null
  }));

  const validationStatus: ValidationStatus =
    fixture.validation?.status === "invalid"
      ? "invalid"
      : fixture.validation?.status === "warning"
        ? "warning"
        : "valid";

  return {
    trip_id: fixture.trip_id,
    destination_id: destId,
    title_vi: destId === "nha-trang" ? "Lịch trình Nha Trang" : "Lịch trình Đà Lạt",
    days,
    validation_status: validationStatus,
    is_valid: fixture.validation?.is_valid ?? true,
    planner_rounds_used: fixture.planner_rounds ?? 1,
    max_rounds_limit: 4,
    max_rounds_exhausted: scenario === "max_rounds_exhausted",
    violations,
    summary: {
      total_cost_vnd: fixture.validation?.summary?.total_cost_vnd ?? 0,
      has_incomplete_budget: fixture.validation?.summary?.has_incomplete_budget ?? false,
      budget_limit_vnd: null,
      total_activity_minutes: fixture.validation?.summary?.total_activity_minutes ?? {},
      total_walking_distance_m: fixture.validation?.summary?.total_walking_distance_m ?? {},
      unverified_walking_legs: fixture.validation?.summary?.unverified_walking_legs ?? 0
    },
    routing_notice: {
      status: (fixture.validation?.summary?.unverified_walking_legs ?? 0) > 0 ? "unavailable" : "ok",
      source: "openrouteservice",
      verified_at: null,
      message_vi: (fixture.validation?.summary?.unverified_walking_legs ?? 0) > 0 ? "Lộ trình chưa xác minh" : null,
      next_action_vi: (fixture.validation?.summary?.unverified_walking_legs ?? 0) > 0 ? "Kiểm tra trước khi khởi hành" : null
    }
  };
}
