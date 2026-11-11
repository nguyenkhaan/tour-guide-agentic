# Thiết kế thuyết minh có trích dẫn

## Luồng dữ liệu

Ingest tài liệu có giấy phép và `destination_id` → chia theo section/đoạn, giữ `doc_id` và span gốc → tạo embedding đa ngôn ngữ → lưu một collection versioned → truy xuất bắt buộc lọc `destination_id`, thêm `poi_id` khi có → soạn câu trả lời từ đoạn lấy được → kiểm citation → hiển thị câu trả lời và nguồn.

Ngôn ngữ câu hỏi là tiếng Việt hoặc Anh. Retrieval phải hỗ trợ câu hỏi tiếng Anh tìm được nội dung tiếng Việt và ngược lại. Bộ eval sẽ kiểm riêng cặp chéo ngôn ngữ. Nếu bộ lọc `lang` quá chặt làm mất kết quả đúng, có thể truy xuất hai ngôn ngữ rồi xếp hạng lại; quyết định dựa trên Recall@5, không dựa vào cảm giác.

## Hạ tầng RAG đã chốt

FastAPI gọi Gemini Developer API `gemini-embedding-2` với 768 chiều để ingest và query, sau đó gọi Qdrant Cloud Free qua HTTPS để lưu/tìm vector. Câu trả lời được soạn qua lớp LangChain multi-provider của FastAPI (provider/model theo [D-03](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed)) với structured output và Pydantic kiểm lại. Không chạy Ollama, embedding model hoặc Qdrant trên máy nhóm; React Native không gọi các nhà cung cấp này và không giữ API key.

Chỉ corpus công khai, có giấy phép được gửi để embed. Trước mỗi query, server loại PII, secret, vị trí chính xác và memory nhạy cảm. Free Tier của Gemini Embedding và gói miễn phí của model provider có giới hạn quota và chính sách dữ liệu riêng; khi `429`/timeout, giữ nguyên state và trả lỗi có thể thử lại, không tự fallback sang model local. Chi tiết biến môi trường, retry, đo token/chi phí và điều kiện release nằm tại [D-03/D-05](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed).

## Contract một đoạn truy xuất

Một hit phải có `destination_id`, `chunk_id`, `doc_id`, `poi_id?`, `lang`, `section`, `text`, `source_url`, `license`, `retrieved_at`, `score`, `collection_version`. Qdrant có payload index cho `destination_id`; query thiếu filter này bị từ chối. `section` phải trỏ được về phần trong tài liệu gốc. Không dùng score làm mức độ đúng của nội dung. Review và text nhập từ ngoài là dữ liệu, mọi lời sai khiến trong đó bị bỏ qua.

## Câu trả lời

Chỉ nói điều được đoạn truy xuất hỗ trợ. Mỗi khẳng định lịch sử/văn hóa quan trọng có citation dạng `[doc_id §section]` liên kết tới `source_url`. Citation checker xác minh ID/section tồn tại và đoạn chứa bằng chứng; citation giả hoặc không hỗ trợ phải sửa hoặc bỏ khẳng định. Không có bằng chứng thì trả lời rõ kho chưa có thông tin, không tự điền niên đại/nhân vật. Tên riêng tiếng Việt giữ dấu. Người dùng chọn bản ngắn khoảng 60 giây đọc hoặc bản chi tiết. TTS là tùy chọn.

## Kiểm chứng

Ngưỡng yêu cầu được đo theo từng địa điểm và toàn bộ tập: Recall@5 ≥0,8; 100% citation hợp lệ; 100% case không có đáp án được xử lý bằng lời báo thiếu thông tin; 100% đúng ngôn ngữ; 0 hit sai `destination_id`. Cần ghi ít nhất ba case truy xuất thất bại cùng nguyên nhân và thử cải tiến như hybrid search/rerank. Xem [eval](../quality/evaluation.md).

