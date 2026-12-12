import { BookOpenText, CalendarDays, CircleCheck, CloudSun, Route, Sparkles, Wallet, type LucideIcon } from "lucide-react-native";

import type { ApiClientError, ApiErrorKind } from "../../api/client/errors";
import type { UiLanguage } from "../../config/uiLanguage";

/** API failures that switch a conversation screen into the labeled demo fallback. */
export function isDemoFallbackKind(kind: ApiErrorKind): boolean {
  return kind === "unavailable" || kind === "server";
}

const destinationNames: Record<string, string> = { "da-lat": "Đà Lạt", "nha-trang": "Nha Trang" };

/** Display name for a destination id; never echoes the raw id. */
export function destinationLabel(destinationId: string | null | undefined, language: UiLanguage = "vi"): string {
  return (destinationId && destinationNames[destinationId]) || (language === "en" ? "Your destination" : "Điểm đến của bạn");
}

export type ProgressStep = { label: string; Icon: LucideIcon };

const progressSteps: Record<string, ProgressStep> = {
  loading_context: { label: "Đọc lịch trình", Icon: CalendarDays },
  retrieving: { label: "Tra cứu nguồn", Icon: BookOpenText },
  generating: { label: "Soạn câu trả lời", Icon: Sparkles },
  responding: { label: "Hoàn tất", Icon: CircleCheck }
};

/** Maps backend progress stage codes to friendly steps; unknown stages are hidden. */
export function friendlyProgress(stages: readonly string[]): ProgressStep[] {
  const seen = new Set<string>();
  return stages.flatMap((stage) => {
    const step = progressSteps[stage];
    if (!step || seen.has(stage)) return [];
    seen.add(stage);
    return [step];
  });
}

export function sendErrorCopy(error: ApiClientError): string {
  if (error.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (error.status === 404) return "Không tìm thấy hội thoại này.";
  if (error.kind === "conflict") return "Hội thoại đã được lưu trữ hoặc ngữ cảnh đã thay đổi nên không thể gửi tin nhắn.";
  if (error.kind === "validation_error") return "Tin nhắn chưa hợp lệ. Hãy kiểm tra và thử lại.";
  if (error.kind === "server") return "Máy chủ chưa thể gửi tin nhắn. Hãy thử lại.";
  if (error.kind === "unavailable") return "Dịch vụ tạm thời không khả dụng. Hãy thử lại.";
  if (error.kind === "cancelled") return "Yêu cầu đã bị huỷ.";
  return "Đã xảy ra lỗi chưa xác định. Hãy thử lại.";
}

export function actionErrorCopy(error: ApiClientError, action: "create" | "archive" | "restore", language: UiLanguage = "vi"): string {
  if (language === "en") {
    const verb = action === "create" ? "create the conversation" : action === "archive" ? "archive the conversation" : "restore the conversation";
    if (error.kind === "unauthorized") return "Your session has expired. Please sign in again.";
    if (error.kind === "conflict") return `Cannot ${verb} because its status changed. Refresh the list.`;
    if (error.kind === "validation_error") return `The request to ${verb} is invalid.`;
    return `Could not ${verb}. Please try again.`;
  }
  const verb = action === "create" ? "tạo cuộc trò chuyện" : action === "archive" ? "lưu trữ hội thoại" : "khôi phục hội thoại";
  if (error.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (error.kind === "conflict") return `Không thể ${verb} vì trạng thái đã thay đổi. Hãy tải lại danh sách.`;
  if (error.kind === "validation_error") return `Yêu cầu ${verb} chưa hợp lệ.`;
  return `Chưa thể ${verb} lúc này. Hãy thử lại.`;
}

export function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

/** "Vừa xong", "15 phút trước", "Hôm qua", or a dd/mm/yyyy date. */
export function relativeDate(value: string, now: Date = new Date(), language: UiLanguage = "vi"): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return language === "en" ? "Unknown time" : "Chưa rõ thời gian";
  const minutes = Math.floor((now.getTime() - date.getTime()) / 60_000);
  if (minutes < 1) return language === "en" ? "Just now" : "Vừa xong";
  if (minutes < 60) return language === "en" ? `${minutes} ${minutes === 1 ? "minute" : "minutes"} ago` : `${minutes} phút trước`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return language === "en" ? `${hours} ${hours === 1 ? "hour" : "hours"} ago` : `${hours} giờ trước`;
  const days = Math.floor(hours / 24);
  if (days === 1) return language === "en" ? "Yesterday" : "Hôm qua";
  if (days < 7) return language === "en" ? `${days} days ago` : `${days} ngày trước`;
  return new Intl.DateTimeFormat(language === "en" ? "en-US" : "vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" }).format(date);
}

/** Citation label: a human title or section only, never a document id or URL. */
export function citationLabel(value: Record<string, unknown>): string {
  const label = value.title ?? value.section;
  return typeof label === "string" && label.trim() ? label.trim() : "Nguồn đã trích dẫn";
}

export type Suggestion = { label: string; question: string; Icon: LucideIcon };

export const tripSuggestions: Suggestion[] = [
  { label: "Lịch trình hôm nay", question: "Lịch trình hôm nay của mình có gì?", Icon: CalendarDays },
  { label: "Thời tiết", question: "Thời tiết những ngày đi thế nào?", Icon: CloudSun },
  { label: "Chi phí", question: "Chi phí dự kiến của chuyến đi là bao nhiêu?", Icon: Wallet },
  { label: "Di chuyển", question: "Di chuyển giữa các điểm dừng thế nào?", Icon: Route }
];
