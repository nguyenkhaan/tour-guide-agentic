/**
 * Server stand-in for a chat message that held only health/private text (UC-07: such text is never
 * stored or sent to a provider before consent). Must match PRIVATE_INPUT_PLACEHOLDER in
 * apps/backend/src/modules/memory_proposal/memory_proposal_service.py.
 */
export const PRIVATE_INPUT_PLACEHOLDER = "[Thông tin riêng tư chỉ được giữ tạm để bạn chọn cách sử dụng.]";

/** What the transcript shows instead of the raw placeholder string. */
export const PRIVATE_INPUT_LABEL = "Đã ẩn thông tin sức khỏe/cá nhân khỏi lịch sử trò chuyện";

export function isPrivateInputPlaceholder(content: string | null | undefined): boolean {
  return content?.trim() === PRIVATE_INPUT_PLACEHOLDER;
}
