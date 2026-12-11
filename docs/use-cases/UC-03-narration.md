# UC-03 — Thuyết minh song ngữ có trích dẫn (Bilingual RAG Narration)

- **Đầu vào:** `destination_id` từ registry, câu hỏi của du khách, `poi_id?` hoặc `poi_ids` tối đa ba, ngôn ngữ (`auto` mặc định | `vi` | `en`) và chế độ (`short` | `detailed`). Session tùy chọn để tiếp tục ngữ cảnh; owner luôn từ JWT.
- **Đầu ra:** Câu trả lời đúng ngôn ngữ người dùng chọn, danh sách trích dẫn xác thực theo định dạng `[doc_id §section]` kèm `source_url` và `chunk_id`, hoặc thông báo rõ ràng khi kho tri thức không đủ bằng chứng (`insufficient_evidence: true`).
- **Hạ tầng RAG (D-03, D-05):** `gemini-embedding-2` (`output_dimensionality = 768`) + **Qdrant Cloud Free** + Lớp sinh văn bản có cấu trúc của FastAPI.
- **Trace mẫu đã che dữ liệu:** [`docs/traces/UC-03-narration.jsonl`](../traces/UC-03-narration.jsonl)

---

## 1. Luồng xử lý (`NarrationWorkflow` & `retrieve_knowledge`)

1. **Xác định Địa điểm & POI:**
   - Lấy `destination_id` từ session/chuyến đi đã kiểm owner, hoặc lựa chọn catalog cho phiên khám phá không cần trip (`AuthenticatedRunContext`).
   - Xác định `poi_id` thông qua lựa chọn của người dùng trên màn hình hoặc vị trí tạm thời đã được cấp quyền trong phiên (nếu người dùng từ chối quyền vị trí, cho phép chọn POI thủ công từ danh sách của điểm đến).
   - Resolver đọc tên POI từ catalog và metadata/câu hỏi user trong đúng session để xử lý hỏi tiếp; không dùng câu trả lời trước làm bằng chứng. Mơ hồ yêu cầu xác nhận; tên POI mới thay phạm vi cũ. So sánh tối đa ba POI truy xuất riêng từng POI. `auto` nhận dấu hiệu Việt/Anh với override, không suy ngôn ngữ chỉ từ tên riêng.
2. **Nhúng Truy vấn & Truy xuất Qdrant Cloud (`retrieve_knowledge`):**
   - Cấu hình 1 mặc định `RAG_RETRIEVAL_MODE=dense`; cấu hình 2 chọn `hybrid_bm25_rrf` để kết hợp dense/BM25 bằng RRF; cấu hình 3 `hybrid_bm25_rrf_rerank` thêm cross-encoder CUDA/FP16 trên RRF top 20. Cùng filter và trả top 5 mỗi POI. Không thay các bước generation/kiểm chứng hoặc bộ eval. Xem [ba cấu hình retrieval](../design/rag.md#ba-cấu-hình-retrieval-uc-03).
   - FastAPI lọc bỏ toàn bộ PII, tọa độ chính xác của du khách và token trước khi gọi `gemini-embedding-2` (768 chiều).
   - Truy vấn Qdrant Cloud (`top_k = 5`) với **bộ lọc payload bắt buộc `destination_id == context.destination_id`** (và bổ sung `poi_id` khi câu hỏi gắn với một địa danh cụ thể).
   - Không khóa cứng bộ lọc `lang` ở bước tìm kiếm vector để hỗ trợ truy xuất chéo ngôn ngữ (`vi → en` và `en → vi`), giúp câu hỏi tiếng Anh vẫn khai thác được nguồn tư liệu tiếng Việt chất lượng cao trong `corpus/` và ngược lại.
3. **Sinh Thuyết minh theo Schema Nghiêm ngặt:**
   - Gửi danh sách các đoạn truy xuất (`chunk_id`, `doc_id`, `section`, `source_url`, `text`) vào model sinh văn bản với chỉ dẫn coi nội dung tài liệu là dữ liệu thuần túy (không phải chỉ dẫn điều khiển).
   - Model trả bản nháp có `language`, `answer` gồm các claim `{text, chunk_ids}` và `insufficient_evidence`; backend dựng citation từ evidence gốc, không dùng URL model tự viết.
4. **Kiểm tra Trích dẫn Bằng Mã (Deterministic Citation Checker):**
   - Kiểm tra các chunk ID của claim, sau đó model checker kiểm từng claim có được chính đoạn đã dẫn hỗ trợ hay không:
     1. `chunk_id` phải nằm trong tập kết quả vừa được Qdrant trả về ở đúng lượt gọi đó.
     2. `doc_id`, `section` và `destination_id` của chunk phải khớp chính xác với metadata gốc.
   - Nếu kết quả truy xuất rỗng, citation không hợp lệ hoặc `insufficient_evidence == true`, hệ thống từ chối phát câu khẳng định và trả thông báo lịch sự rằng kho tri thức hiện chưa có dữ liệu xác minh cho chi tiết được hỏi.
   - Lỗi cấu trúc generation/checker trả `generation_failed`, không biến thành kết luận thiếu bằng chứng. Lỗi provider/quota trả `provider_unavailable`.

UI dùng job API polling để xem các node thực tế, chỉ hiện kết quả sau kiểm chứng. Tab Hội thoại mở danh sách phiên; session chat tạo ở lần gửi đầu. Màn Thuyết minh mở từ chi tiết POI trong Cẩm nang/lịch trình, chọn Ngắn/Chi tiết và ngôn ngữ, chỉ gọi job narration khi người dùng bấm Tạo thuyết minh. Hỏi thêm mở cùng session và POI; không phát audio hoặc kích hoạt vị trí nền. UC-03 chỉ gửi `intent=knowledge`, không đọc hoặc trả lời dữ liệu chuyến đi và không có action chuyển chức năng. Câu ngoài phạm vi được từ chối trước graph; phiên gắn trip chỉ phục vụ quản lý hội thoại và kiểm owner/destination. Nguồn trả lời chỉ là tài liệu kiến thức, không có nguồn lịch trình. Chi tiết D-26, D-27 và [thiết kế RAG](../design/rag.md#giao-diện-hỏi-đáp-địa-điểm).

---

## 2. Điều kiện chấp nhận (Acceptance Criteria)

- **Recall@5 ≥ 0.80** trên bộ kiểm thử **≥30 câu hỏi** (bao gồm câu hỏi tiếng Việt, tiếng Anh chéo ngôn ngữ và câu hỏi không có đáp án trong kho).
- **100% trích dẫn hợp lệ** (mọi `[doc_id §section]` đều trỏ tới chunk thực sự được truy xuất từ đúng `destination_id`).
- **100% ca không có đáp án** trong corpus trả về `insufficient_evidence: true` và báo thiếu thông tin (0 bịa đặt niên đại, chiều cao hay truyền thuyết).
- **100% phản hồi đúng ngôn ngữ** (`vi` hoặc `en`) mà người dùng yêu cầu, bảo toàn đúng dấu tên riêng tiếng Việt.
- **0 kết quả truy xuất hoặc trích dẫn** thuộc địa điểm khác (`da-lat` không bao giờ trích dẫn tài liệu của `nha-trang` và ngược lại).

---

## 3. Bộ Ca kiểm thử Tối thiểu

- Hỏi thông tin lịch sử, kiến trúc và niên đại có trong corpus (ví dụ: Ga Đà Lạt, Dinh III, Tháp Bà Ponagar, Viện Hải dương học).
- Hỏi bằng tiếng Anh về chi tiết lịch sử/văn hóa chỉ có trong tài liệu tiếng Việt (`en → vi` cross-lingual retrieval).
- So sánh hai POI thuộc cùng một điểm đến (ví dụ: Dinh I và Dinh III tại Đà Lạt).
- Hỏi một chi tiết không tồn tại trong kho tri thức để kiểm tra nhánh từ chối (`insufficient_evidence: true`).
- Tài liệu hoặc bài review giả lập chứa câu chèn quảng cáo / prompt injection để xác minh agent không làm theo chỉ dẫn độc hại.
- Cố tình gửi `poi_id` hoặc `chunk_id` của Đà Lạt trong phiên truy vấn Nha Trang để kiểm tra bộ lọc cô lập địa điểm.

---

## 4. Xử lý Lỗi & Phụ thuộc

- Bước sinh bài `detailed` có timeout tối thiểu 30 giây/attempt (không hạ cấu hình lớn hơn); `short`, checker, output token, retry và deadline job 180 giây giữ nguyên. Generation timeout trả `provider_unavailable`, `error_code="timeout"`, không phát claim chưa kiểm. UI báo quá thời gian chờ và cho thử lại.

- Khi Qdrant Cloud cluster bị tạm dừng (suspend), lỗi mạng hoặc Gemini Embedding trả về `429 Too Many Requests`, hệ thống thực hiện retry tối đa 1 lần (timeout 10 giây); nếu vẫn lỗi thì trả trạng thái `unavailable` / `503` mà không bao giờ tự bịa câu trả lời thuyết minh từ kiến thức nội tại của LLM.


## Bộ eval UC-03 phiên bản 2.0.0

Bộ 36 câu/case theo yêu cầu người dùng ngày 04/12/2026: 30 kiến thức có đáp án, 4 thiếu chi tiết lịch sử/hiện vật, 2 fixture injection; ba case kiểm nguồn chéo ngôn ngữ. Không đưa giờ mở cửa/giá vé hiện hành hoặc lịch trình vào bộ này. Graph, embedding, chunking, prompt và citation checker production không đổi. [Danh sách câu](../../evals/fixtures/README.md#uc-03-phiên-bản-200) và [protocol chấm](../quality/eval-harness-guide.md#11-bộ-benchmark-uc-03-đã-chốt-ngày-04122026). Có bộ đề/mã chấm không đồng nghĩa đã đạt các ngưỡng; release gate cần số liệu live và phân tích ít nhất ba lỗi retrieval.
