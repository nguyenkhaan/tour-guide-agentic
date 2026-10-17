# UC-03 — Thuyết minh song ngữ có trích dẫn

**Đầu vào:** câu hỏi, `poi_id?`, ngôn ngữ `vi/en`, chế độ ngắn/chi tiết. **Đầu ra:** câu trả lời theo ngôn ngữ người dùng, citation `[doc_id §section]` có URL, hoặc lời báo không có thông tin.

## Luồng

1. Xác định POI qua lựa chọn của người dùng hoặc vị trí đã được cho phép trong phiên. Nếu không rõ, hỏi/cho chọn POI.
2. Gọi retrieval có metadata và khả năng chéo ngôn ngữ theo [thiết kế RAG](../design/rag.md).
3. Soạn thuyết minh từ các đoạn đã truy xuất, giữ dấu tên riêng tiếng Việt, độ dài phù hợp chế độ chọn.
4. Citation checker xác thực từng `[doc_id §section]` và bằng chứng. Không đủ bằng chứng thì bỏ khẳng định hoặc báo kho chưa có thông tin.
5. TTS nếu nhóm làm thêm chỉ đọc câu trả lời đã qua kiểm, không tạo nội dung riêng.

## Điều kiện chấp nhận

- Recall@5 ≥0,8 trên bộ ≥30 câu có cả câu không có đáp án.
- 100% citation hợp lệ; 100% case không có đáp án được báo thiếu thông tin; 100% đúng ngôn ngữ.
- Phân tích ít nhất ba lỗi retrieval bằng trace và kết quả trước/sau cải tiến.

## Case tối thiểu

Niên đại; tiếng Anh hỏi chi tiết chỉ có nguồn tiếng Việt; so sánh hai POI; chi tiết không có trong kho; tài liệu chứa chỉ dẫn quảng cáo. Nội dung câu hỏi và gold citation phải được viết cho dữ liệu Đà Lạt thật đã thu thập, không sao chép ví dụ Huế/Hội An thành dữ liệu Đà Lạt.

## Lỗi và phụ thuộc

Index lỗi hoặc retrieval rỗng: báo không thể xác minh, không bịa. Citation checker lỗi: không phát câu trả lời có khẳng định chưa kiểm. Gemini/Qdrant Cloud timeout hoặc quota lỗi: giữ state, trả lỗi có thể thử lại; ứng dụng không gọi trực tiếp hoặc tự chuyển sang model local. Phụ thuộc kho dữ liệu/giấy phép, cấu hình [D-03/D-05](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed) và eval gold sections.

