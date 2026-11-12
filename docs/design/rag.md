# Thiết kế thuyết minh có trích dẫn

## Luồng dữ liệu

Ingest tài liệu có giấy phép và `destination_id` → chia theo section/đoạn, giữ `doc_id` và span gốc → tạo embedding đa ngôn ngữ → lưu một collection versioned → truy xuất bắt buộc lọc `destination_id`, thêm `poi_id` khi có → soạn câu trả lời → kiểm bằng chứng từng khẳng định → hiển thị câu trả lời và nguồn.

Ngôn ngữ câu hỏi là tiếng Việt hoặc Anh. Retrieval phải hỗ trợ câu hỏi tiếng Anh tìm được nội dung tiếng Việt và ngược lại. Bộ eval sẽ kiểm riêng cặp chéo ngôn ngữ. Nếu bộ lọc `lang` quá chặt làm mất kết quả đúng, có thể truy xuất hai ngôn ngữ rồi xếp hạng lại; quyết định dựa trên Recall@5, không dựa vào cảm giác.

## Hạ tầng RAG đã chốt

FastAPI gọi Gemini Developer API `gemini-embedding-2` với 768 chiều để ingest và query, sau đó gọi Qdrant Cloud Free qua HTTPS để lưu/tìm vector. Câu trả lời được soạn qua lớp LangChain multi-provider của FastAPI (provider/model theo [D-03](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed)) với structured output và Pydantic kiểm lại. Không chạy Ollama, embedding model hoặc Qdrant trên máy nhóm; React Native không gọi các nhà cung cấp này và không giữ API key.

Chỉ corpus công khai, có giấy phép được gửi để embed. Trước mỗi query, server loại PII, secret, vị trí chính xác và memory nhạy cảm. Free Tier của Gemini Embedding và gói miễn phí của model provider có giới hạn quota và chính sách dữ liệu riêng; khi `429`/timeout, giữ nguyên state và trả lỗi có thể thử lại, không tự fallback sang model local. Chi tiết biến môi trường, retry, đo token/chi phí và điều kiện release nằm tại [D-03/D-05](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed).

## Chuẩn bị và tạo embedding cho corpus

Từ thư mục gốc repo, chạy preview để xem số chunk và lý do bỏ qua từng file. Thêm `--document <doc_id>` nhiều lần để chọn tài liệu mẫu. Thêm `--show-chunks` để đọc nội dung từng chunk ngay trong terminal.

```sh
uv run --locked --directory apps/backend python -B -m scripts.prepare_corpus
```

Script đọc đường dẫn từ manifest và chọn tài liệu có nội dung, metadata hợp lệ, nguồn đã duyệt và giấy phép phù hợp. Phần mở đầu dùng mục `Tổng quan` hoặc `Overview`. `source_start` và `source_end` là offset ký tự trên phần thân Markdown đã chuẩn hóa xuống dòng.

Đặt `GEMINI_API_KEY` trong `apps/backend/.env` rồi thêm `--embed --output <đường-dẫn.jsonl>` vào lệnh trên để tạo và lưu vector 768 chiều. Dùng đường dẫn ngoài repo để giữ kết quả trên máy. CLI gửi tối đa 16 chunk mỗi nhóm, chờ 15 giây giữa các nhóm và thử lại tối đa một lần khi gặp lỗi tạm thời. Với HTTP 429, CLI dùng `Retry-After` nếu có hoặc chờ 60 giây.

Mỗi dòng JSONL chứa một chunk với `point_id`, `chunk_id`, nội dung `text`, metadata tài liệu và nguồn, `embedding_model`, `vector_size`, `schema_version` và toàn bộ `vector`. File đích chỉ được cập nhật sau khi tất cả vector được tạo và ghi thành công. Nếu bỏ `--output`, terminal in năm giá trị đầu mỗi vector và kết quả chỉ tồn tại trong bộ nhớ. Bước đưa file vào collection Qdrant versioned chạy riêng.

## Contract một đoạn truy xuất

Một hit phải có `destination_id`, `chunk_id`, `doc_id`, `poi_id?`, `lang`, `section`, `text`, `source_url`, `license`, `retrieved_at`, `score`, `collection_version`. Qdrant có payload index cho `destination_id`; query thiếu filter này bị từ chối. `section` phải trỏ được về phần trong tài liệu gốc. Không dùng score làm mức độ đúng của nội dung. Review và text nhập từ ngoài là dữ liệu, mọi lời sai khiến trong đó bị bỏ qua.

Tool chỉ đọc `retrieve_knowledge` dùng `destination_id` từ ngữ cảnh đã xác thực khi được gắn vào registry của luồng thuyết minh. Tool nhận câu hỏi và `poi_id` tùy chọn, loại các định danh và secret nhận diện được, từ chối ngữ cảnh riêng tư nhận diện được, rồi gửi câu hỏi công khai tới Gemini theo dạng `task: search result | query: …`. Dạng tài liệu hiện có là `title: … | text: …` và dùng cùng model 768 chiều. Truy vấn top 5 trên `narration_uc03_v1` áp dụng `destination_id` và `poi_id` khi có, để mở bộ lọc ngôn ngữ. Kết quả trả lại các filter đã dùng cùng đoạn bằng chứng, URL và span; khi không có hit, trạng thái là `no_evidence`.

Từ thư mục `apps/backend`, dùng lệnh dưới đây để kiểm retrieval bằng một câu hỏi công khai. Cần `GEMINI_API_KEY`, `QDRANT_URL` và `QDRANT_API_KEY` từ cấu hình backend, cùng collection đã nhập dữ liệu.

```sh
uv run --locked python -B -m scripts.retrieve_knowledge --destination da-lat --poi da-lat:poi:002 --query "When was Da Lat Railway Station built?"
```

## Câu trả lời

`POST /api/narration` nhận JWT và các trường `destination_id`, `question`, `language` (`vi` hoặc `en`), `mode` (`short` hoặc `detailed`), `poi_id?` và `agent_session_id?`. Khi gửi session, backend kiểm owner, trạng thái và điểm đến trước khi gọi provider và kiểm lại trong transaction lưu hai message cùng citation. Client dùng `status` (`completed`, `insufficient_evidence`, `provider_unavailable`), `retryable` và `progress` để hiển thị kết quả. `progress` là danh sách các bước đã đi qua trong response cuối.

LangGraph gửi câu hỏi, hướng dẫn hệ thống và các hit retrieval vào model. Bản nháp chứa từng khẳng định với một hoặc nhiều `chunk_ids` hỗ trợ. Backend đối chiếu ID với hit của lượt hiện tại rồi gọi model một lượt để kiểm từng khẳng định dựa trên các đoạn mà khẳng định đó trích dẫn. Backend ghép các ý đạt và lấy `doc_id`, `section`, URL cùng văn bản chunk trực tiếp từ hit. Nếu không còn ý nào đạt hoặc checker lỗi, backend báo thiếu thông tin. Câu hỏi khẩn cấp dùng các hit hotline chính thức đã duyệt và kèm lời nhắc liên hệ cơ quan địa phương phù hợp. Trace ghi retrieval, các lượt gọi model và kết quả kiểm. Backend lưu câu hỏi đã lọc, câu trả lời và các nguồn trong hội thoại.

Từ `apps/backend`, kiểm luồng bằng câu hỏi công khai sau. Lệnh dùng cấu hình provider của backend, giữ trace trong bộ nhớ và chỉ đọc Qdrant.

```sh
uv run --locked python -B -m scripts.smoke_narration --destination da-lat --poi da-lat:poi:002 --language en --query "When was Da Lat Railway Station built?"
```

Prompt yêu cầu model trả lời trực tiếp từ ngữ cảnh, giữ dấu tên riêng tiếng Việt và dùng ngôn ngữ cùng chế độ ngắn/chi tiết được yêu cầu. Mỗi ý được giữ có citation dạng `[doc_id §section]` liên kết tới `source_url` của đoạn hỗ trợ.

## Kiểm chứng

Ngưỡng yêu cầu được đo theo từng địa điểm và toàn bộ tập: Recall@5 ≥0,8; 100% citation hợp lệ; 100% case không có đáp án được xử lý bằng lời báo thiếu thông tin; 100% đúng ngôn ngữ; 0 hit sai `destination_id`. Cần ghi ít nhất ba case truy xuất thất bại cùng nguyên nhân và thử cải tiến như hybrid search/rerank. Xem [eval](../quality/evaluation.md).

