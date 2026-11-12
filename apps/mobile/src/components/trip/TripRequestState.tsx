import { EmptyState, RetryState, ScreenLoader } from "../AsyncState";
import { useTripDraft } from "../../features/trip/TripDraftContext";

export function TripRequestState({ onSuccess }: { onSuccess?: () => void }) {
  const { busy, error, retryRequest } = useTripDraft();
  if (busy) return <ScreenLoader label="Đang gửi yêu cầu và xử lý hồ sơ…" />;
  if (!error) return null;
  if (error.kind === "conflict") return <EmptyState title="Hồ sơ đã thay đổi" message="Không ghi đè hồ sơ mới hơn. Nội dung đang nhập vẫn được giữ. Quay lại chọn điểm đến để bắt đầu một hồ sơ mới; chức năng tải lại toàn bộ profile chưa có API." />;
  if (error.kind === "unauthorized") return <EmptyState title="Cần đăng nhập lại" message="Phiên đăng nhập không còn hợp lệ. Nội dung đang nhập vẫn được giữ trong phiên ứng dụng." />;
  return <RetryState title={error.kind === "validation_error" ? "Yêu cầu chưa hợp lệ" : "Chưa xử lý được yêu cầu"} message={error.kind === "validation_error" ? "Kiểm tra dữ liệu: chuyến đi tối đa 5 ngày, từ 1 đến 6 người và điểm đến còn được hỗ trợ." : "Máy chủ tạm lỗi hoặc phản hồi quá lâu. Nội dung của bạn vẫn được giữ; thử lại có thể tạo một lượt xử lý mới."} onRetry={() => { void retryRequest().then((ok) => { if (ok) onSuccess?.(); }); }} />;
}
