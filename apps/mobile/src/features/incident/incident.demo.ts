import { BatteryLow, CircleHelp, CloudRain, Clock, DoorClosed, type LucideIcon } from "lucide-react-native";

/** Labeled demo data for the incident flow (no incident API yet). Never sent to the backend. */
export type DemoIncidentType = { id: string; label: string; caption: string; Icon: LucideIcon };

export const DEMO_INCIDENT_TYPES: DemoIncidentType[] = [
  { id: "rain", label: "Mưa lớn", caption: "Không thể đi ngoài trời", Icon: CloudRain },
  { id: "closed", label: "Địa điểm đóng cửa", caption: "Điểm đến không mở", Icon: DoorClosed },
  { id: "late", label: "Bị trễ giờ", caption: "Không kịp lịch kế tiếp", Icon: Clock },
  { id: "tired", label: "Cảm thấy mệt", caption: "Muốn đi nhẹ nhàng hơn", Icon: BatteryLow },
  { id: "other", label: "Vấn đề khác", caption: "Mô tả trong ghi chú", Icon: CircleHelp }
];

export type DemoAffectedSlot = { time: string; place: string; state: "done" | "affected" | "kept"; note?: string };

const affected: Record<string, { day: string; slots: DemoAffectedSlot[] }> = {
  "da-lat": {
    day: "Ngày 2",
    slots: [
      { time: "08:00", place: "Ga Đà Lạt", state: "done", note: "Đã tham quan · giữ nguyên" },
      { time: "10:30", place: "Thác Datanla", state: "affected", note: "Hoạt động ngoài trời" },
      { time: "14:00", place: "Hồ Tuyền Lâm", state: "affected", note: "Hoạt động ngoài trời" },
      { time: "18:30", place: "Chợ Đà Lạt", state: "kept", note: "Không bị ảnh hưởng" }
    ]
  },
  "nha-trang": {
    day: "Ngày 2",
    slots: [
      { time: "08:00", place: "Tháp Bà Ponagar", state: "done", note: "Đã tham quan · giữ nguyên" },
      { time: "10:30", place: "Hòn Chồng", state: "affected", note: "Hoạt động ngoài trời" },
      { time: "14:00", place: "Hòn Tằm", state: "affected", note: "Cần đi tàu" },
      { time: "18:30", place: "Viện Hải dương học Nha Trang", state: "kept", note: "Không bị ảnh hưởng" }
    ]
  }
};

export function demoImpact(destinationId: string | undefined) {
  return affected[destinationId ?? ""] ?? affected["da-lat"]!;
}

export type DemoOption = { id: string; title: string; replacement: string; newTime: string; travel: string; cost: string; booking: string; warning?: string };

const options: Record<string, DemoOption[]> = {
  "da-lat": [
    { id: "a", title: "Chuyển sang điểm trong nhà", replacement: "Dinh Bảo Đại", newTime: "10:30 – 12:00", travel: "Khoảng 15 phút", cost: "Chưa xác minh", booking: "Không ảnh hưởng đặt chỗ" },
    { id: "b", title: "Dời hoạt động sang chiều", replacement: "Thác Datanla (giữ nguyên)", newTime: "15:30 – 17:00", travel: "Không đổi", cost: "Không đổi", booking: "Không ảnh hưởng đặt chỗ", warning: "Vẫn có thể mưa vào buổi chiều" },
    { id: "c", title: "Rút gọn ngày, nghỉ ngơi", replacement: "Bỏ Hồ Tuyền Lâm", newTime: "Nghỉ từ 12:00", travel: "Giảm di chuyển", cost: "Giảm chi phí", booking: "Không ảnh hưởng đặt chỗ" }
  ],
  "nha-trang": [
    { id: "a", title: "Chuyển sang điểm trong nhà", replacement: "Viện Hải dương học Nha Trang", newTime: "10:30 – 12:00", travel: "Khoảng 20 phút", cost: "Chưa xác minh", booking: "Không ảnh hưởng đặt chỗ" },
    { id: "b", title: "Dời chuyến ra đảo", replacement: "Hòn Tằm (ngày 3)", newTime: "Ngày 3, 09:00", travel: "Không đổi", cost: "Chưa xác minh", booking: "Cần đổi vé tàu — cần bạn duyệt riêng", warning: "Thay đổi đặt chỗ phải được xác nhận riêng" }
  ]
};

export function demoOptions(destinationId: string | undefined): DemoOption[] {
  return options[destinationId ?? ""] ?? options["da-lat"]!;
}
