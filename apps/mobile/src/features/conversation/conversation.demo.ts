import type { AgentSession, Message } from "../../api/client/tourGuideApi";

/**
 * Demo fixtures for the conversation screens. They are shown only together with a
 * DemoBanner when the conversation API is missing or failing, and are never sent to
 * the backend. No coordinates, personal data, prices or opening hours.
 */
export const DEMO_ID_PREFIX = "demo-";
export const DEMO_REPLY_DELAY_MS = 600;

export function isDemoId(id: string): boolean {
  return id.startsWith(DEMO_ID_PREFIX);
}

const demoTime = (minutesAgo: number) => new Date(Date.now() - minutesAgo * 60_000).toISOString();

export function demoSessions(status: "active" | "archived"): AgentSession[] {
  const all: AgentSession[] = [
    {
      agent_session_id: "demo-session-da-lat",
      archived_at: null,
      created_at: demoTime(60 * 26),
      destination_id: "da-lat",
      kind: "place_qa",
      legacy_general_chat: false,
      status: "active",
      summary: "Gợi ý lịch trình hai ngày ở Đà Lạt, ưu tiên điểm tham quan ngoài trời vào buổi sáng.",
      title: "Lịch trình cuối tuần Đà Lạt",
      trip_id: "demo-trip-da-lat",
      updated_at: demoTime(45)
    },
    {
      agent_session_id: "demo-session-nha-trang",
      archived_at: null,
      created_at: demoTime(60 * 72),
      destination_id: "nha-trang",
      kind: "place_qa",
      legacy_general_chat: false,
      status: "active",
      summary: "Hỏi về cách di chuyển giữa các điểm ven biển và thời điểm tránh nắng gắt.",
      title: "Di chuyển ở Nha Trang",
      trip_id: null,
      updated_at: demoTime(60 * 30)
    },
    {
      agent_session_id: "demo-session-general",
      archived_at: null,
      created_at: demoTime(60 * 24 * 6),
      destination_id: null,
      kind: "assistant_chat",
      legacy_general_chat: false,
      status: "active",
      summary: null,
      title: "Ý tưởng chuyến đi mới",
      trip_id: null,
      updated_at: demoTime(60 * 24 * 5)
    },
    {
      agent_session_id: "demo-session-archived",
      archived_at: demoTime(60 * 24 * 9),
      created_at: demoTime(60 * 24 * 12),
      destination_id: "da-lat",
      kind: "place_qa",
      legacy_general_chat: false,
      status: "archived",
      summary: "Danh sách quán cà phê muốn ghé, đã lưu trữ sau chuyến đi.",
      title: "Quán cà phê yêu thích",
      trip_id: null,
      updated_at: demoTime(60 * 24 * 9)
    }
  ];
  return all.filter((item) => item.status === status);
}

function demoMessage(sessionId: string, index: number, role: "user" | "assistant", content: string, minutesAgo: number): Message {
  return {
    agent_session_id: sessionId,
    citations_json: [],
    content,
    created_at: demoTime(minutesAgo),
    message_id: `${DEMO_ID_PREFIX}message-${sessionId}-${index}`,
    metadata_json: { demo: true },
    role,
    run_id: null
  };
}

export function demoSessionMessages(sessionId: string): Message[] {
  return [
    demoMessage(sessionId, 1, "user", "Mình muốn đi nhẹ nhàng, nên bắt đầu ngày đầu tiên thế nào?", 50),
    demoMessage(sessionId, 2, "assistant", "Đây là câu trả lời minh hoạ. Khi kết nối máy chủ, trợ lý sẽ dựa trên hồ sơ chuyến đi để gợi ý thứ tự điểm dừng và thời gian nghỉ phù hợp với nhịp đi nhẹ nhàng.", 49)
  ];
}

type DemoReplyRule = { keywords: string[]; reply: string };

const demoReplyRules: DemoReplyRule[] = [
  { keywords: ["lịch", "hôm nay", "lich", "ngày mai"], reply: "Câu trả lời minh hoạ: khi có kết nối, trợ lý sẽ đọc lịch trình đã lưu của chuyến đi và tóm tắt các điểm dừng trong ngày theo đúng thứ tự." },
  { keywords: ["thời tiết", "mưa", "nắng", "thoi tiet"], reply: "Câu trả lời minh hoạ: dự báo thời tiết chỉ hiển thị khi máy chủ lấy được dữ liệu thật. Hiện chưa có dữ liệu nên trợ lý không đưa ra dự báo." },
  { keywords: ["chi phí", "giá", "tiền", "ngân sách", "chi phi"], reply: "Câu trả lời minh hoạ: trợ lý chỉ báo chi phí khi có nguồn đã xác minh. Những khoản chưa có nguồn sẽ được ghi là Chưa xác minh." },
  { keywords: ["di chuyển", "đường", "xe", "đi bộ", "di chuyen"], reply: "Câu trả lời minh hoạ: thời gian di chuyển giữa các điểm sẽ được tính từ dịch vụ bản đồ khi kết nối máy chủ. Hiện tuyến đường chưa khả dụng." }
];

const genericDemoReply = "Câu trả lời minh hoạ: trợ lý sẽ trả lời câu hỏi này dựa trên ngữ cảnh chuyến đi khi kết nối lại máy chủ.";

export function demoReplyFor(question: string): string {
  const normalized = question.toLocaleLowerCase("vi-VN");
  return demoReplyRules.find((rule) => rule.keywords.some((keyword) => normalized.includes(keyword)))?.reply ?? genericDemoReply;
}

let demoCounter = 0;

/** Builds a local-only message for the demo composer; never sent to the backend. */
export function localDemoMessage(sessionId: string, role: "user" | "assistant", content: string): Message {
  demoCounter += 1;
  return demoMessage(sessionId, 1000 + demoCounter, role, content, 0);
}

export function isDemoMessage(message: Message): boolean {
  return message.metadata_json?.demo === true;
}
