import type { TraceUcFilter } from '../types/trace';

export interface TraceSubTabMeta {
  id: TraceUcFilter;
  label: string;
  subtitle: string;
}

export const TRACE_UC_TABS: TraceSubTabMeta[] = [
  { id: 'all', label: 'Tất cả', subtitle: 'Toàn bộ lượt thực thi còn hạn trong trace_events' },
  { id: 'UC-01', label: 'UC-01', subtitle: 'Trích hồ sơ chuyến đi & định tuyến (Intake)' },
  { id: 'UC-02', label: 'UC-02', subtitle: 'Lập lịch trình nhiều ngày & Validator (Planner)' },
  { id: 'UC-03', label: 'UC-03', subtitle: 'Thuyết minh RAG song ngữ có trích dẫn' },
  { id: 'UC-04', label: 'UC-04', subtitle: 'Xử lý sự cố, Checkpoint Resume & Compaction' },
  { id: 'UC-06', label: 'UC-06', subtitle: 'Multi-Agent Review (Local, Budget, Safety)' },
  {
    id: 'UC-07',
    label: 'UC-07',
    subtitle: 'Bộ nhớ dài hạn (Memory read/write & ràng buộc sở thích)',
  },
  { id: 'other', label: 'Khác', subtitle: 'Chatbot tổng, Trợ lý chuyến đi, Đặt chỗ, Gợi ý...' },
];

export const TRACE_EVENT_TYPE_LABELS: Record<string, string> = {
  workflow_step: 'Bước xử lý',
  model_call: 'Gọi mô hình (LLM)',
  tool_call: 'Gọi công cụ (Tool)',
  skill_call: 'Nạp kỹ năng (Skill)',
  validator_run: 'Kiểm tra lịch trình (Validator)',
  review_finding: 'Đánh giá Reviewer',
  approval_decision: 'Kiểm tra phê duyệt',
  checkpoint: 'Lưu Checkpoint',
  compaction: 'Tóm tắt ngữ cảnh (Compaction)',
  guardrail: 'Kiểm tra an toàn (Guardrail)',
  error: 'Lỗi thực thi',
};

export const TRACE_PAYLOAD_FIELD_LABELS: Record<string, string> = {
  status: 'Trạng thái',
  duration_ms: 'Thời gian xử lý (ms)',
  code: 'Mã lỗi',
  retryable: 'Có thể thử lại',
  tool_name: 'Tên công cụ',
  permission: 'Quyền công cụ',
  arguments_redacted: 'Tham số đầu vào (đã lọc)',
  result_summary: 'Tóm tắt kết quả công cụ',
  skill_name: 'Tên skill',
  skill_version: 'Phiên bản skill',
  provider: 'Nhà cung cấp',
  model: 'Mô hình cấu hình',
  resolved_model: 'Mô hình thực chạy',
  model_revision: 'Phiên bản mô hình',
  provider_request_id: 'Mã yêu cầu provider',
  model_config_version: 'Phiên bản cấu hình model',
  operation: 'Tác vụ',
  timeout_ms: 'Giới hạn timeout (ms)',
  retry_limit: 'Giới hạn thử lại',
  attempt: 'Lần thực hiện',
  retry_count: 'Số lần thử lại',
  output_token_limit: 'Giới hạn token đầu ra',
  prompt_chars: 'Số ký tự prompt',
  prompt_tokens: 'Token prompt',
  prompt_token_source: 'Nguồn đếm token prompt',
  round: 'Vòng lặp',
  input_tokens: 'Token đầu vào',
  cached_input_tokens: 'Token từ bộ nhớ đệm',
  output_tokens: 'Token đầu ra',
  token_source: 'Nguồn token',
  api_cost_usd: 'Chi phí (USD)',
  cost_status: 'Nguồn chi phí',
  billing_tier: 'Gói thanh toán',
  price_card_version: 'Bảng giá',
  source: 'Nguồn dữ liệu',
  fetched_at: 'Thời điểm tải dữ liệu',
  cache_at: 'Thời điểm cache',
  fallback_used: 'Dùng phương án dự phòng',
  data_status: 'Trạng thái dữ liệu',
  decision: 'Quyết định / Kết luận',
  rule: 'Quy tắc (Rule)',
  violation_refs: 'Tham chiếu vi phạm / Slot',
  citation_refs: 'Tham chiếu trích dẫn',
  action: 'Hành động',
  state_version: 'Phiên bản trạng thái',
  checkpoint_ref: 'Mã checkpoint',
  tokens_before: 'Token trước rút gọn',
  tokens_after: 'Token sau rút gọn',
  summary_ref: 'Mã bản tóm tắt',
  parent_event_id: 'Event cha (parent_event_id)',
  schema_version: 'Phiên bản schema trace',
};

export function formatTraceTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('vi-VN', {
    hour12: false,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export function shortId(id: string | null | undefined, length = 8): string {
  if (!id) return '—';
  return id.length > length ? `${id.slice(0, length)}…` : id;
}

export function formatPayloadScalar(value: unknown): string {
  if (value === null || value === undefined) return 'null';
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  if (typeof value === 'number') return String(value);
  if (typeof value === 'string') return value;
  return JSON.stringify(value, null, 2);
}

export function isStructuredValue(value: unknown): boolean {
  return typeof value === 'object' && value !== null;
}
