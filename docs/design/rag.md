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

### Ba cấu hình retrieval UC-03

`RAG_RETRIEVAL_MODE` bỏ trống hoặc `dense` giữ baseline: một query dense top 5 như trước. Giá trị `hybrid_bm25_rrf` bật cấu hình 2: dense top 20 kết hợp BM25 top 20, hợp nhất theo `chunk_id` bằng RRF với k=60 và hai nhánh có trọng số bằng nhau, trả top 5 cuối cùng cho graph. Candidate depth 20 chỉ phục vụ fusion; không thêm metric Recall@20.

`hybrid_bm25_rrf_rerank` bật cấu hình 3: cùng hai nhánh top 20 và RRF k=60, giữ RRF top 20 rồi chấm bằng cross-encoder `BAAI/bge-reranker-v2-m3` revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`, trả top 5 mỗi POI. Input reranker là cặp query và `title + newline + text`; điểm là logit, chỉ dùng để xếp hạng, tie theo chunk_id. Nội dung/metadata hit không đổi; không dùng score như độ đúng của câu trả lời. Giới hạn tokenizer 1.024 token/cặp, longest-first chỉ trên bản sao input reranker, không sửa chunk đưa vào generation; eval ghi số cặp bị cắt. Chạy CUDA GPU 0, FP16, batch 4, inference_mode/eval; model tải một lần mỗi process, lock giới hạn inference đồng thời. Trọng số safetensors được chuẩn bị sẵn trong cache Hugging Face ngoài repo; request không tự tải model, không dùng remote code. Thiếu dependency/cache/GPU hoặc lỗi suy luận trả `knowledge_reranker: unavailable`; không fallback CPU hoặc cấu hình 2. Đây là ngoại lệ local reranking đã duyệt riêng; embedding và generation vẫn dùng các dịch vụ hiện tại.

Dependency tùy chọn `rerank-gpu` dùng lockfile và index PyTorch CUDA 12.8; môi trường chỉ dùng cấu hình 1/2 không cần tải model/PyTorch. Report eval thêm `scores.reranking` cho từng lượt: cấu hình/model/revision, GPU và phiên bản thư viện, chunk IDs trước/sau, logits, truncated_pairs, cold_start, load_ms, inference_ms và latency_ms gồm cả chờ lock. Context quan sát riêng từng case, không lưu câu hỏi hay text trong bản ghi reranker. Latency graph theo protocol hiện tại bao gồm model load lần đầu nếu chưa nạp trong process; hai injection fixture vẫn dùng synthetic retrieval và không chạy reranker.

BM25 tính TF/DF và độ dài trên `title + text` của payload Qdrant đã lọc đúng destination/POI, với k1=1.5 và b=0.75; token theo từ Unicode, chữ thường và bỏ dấu (giữ số). Dùng IDF dương `log(1 + (N - df + 0.5)/(df + 0.5))`. RRF cộng `1/(60 + rank)` trên hai danh sách, không cộng trực tiếp điểm cosine với BM25. Tie được giải quyết theo chunk_id. Công thức: [BM25, Stanford IR](https://nlp.stanford.edu/IR-book/pdf/irbookonlinereading.pdf) và [RRF, Cormack et al. 2009](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf).

Nhánh BM25 scroll payload của collection hiện tại (không lấy vector), có pagination, cùng validation namespace/version/span/URL như dense; không dùng corpus local hoặc gold để bổ sung evidence. Không lọc ngôn ngữ ở cả hai nhánh. Không cache lexical index để tránh giữ bản cũ khi dữ liệu Qdrant thay đổi; chi phí đọc payload/tính BM25 nằm trong latency eval. Đây là lựa chọn cho corpus nhỏ hiện tại, chưa phải inverted index server-side cho corpus lớn. Lỗi ở một nhánh trả lỗi retrieval, không âm thầm fallback làm sai nhãn cấu hình. Không re-embed hoặc ghi collection. Guardrail injection, generation, prompt và claim checker phía sau giữ nguyên.

Một hit phải có `destination_id`, `chunk_id`, `doc_id`, `poi_id?`, `lang`, `section`, `text`, `source_url`, `license`, `retrieved_at`, `score`, `collection_version`. Qdrant có payload index cho `destination_id`; query thiếu filter này bị từ chối. `section` phải trỏ được về phần trong tài liệu gốc. Không dùng score làm mức độ đúng của nội dung. Review và text nhập từ ngoài là dữ liệu, mọi lời sai khiến trong đó bị bỏ qua.

Tool chỉ đọc `retrieve_knowledge` dùng `destination_id` từ ngữ cảnh đã xác thực khi được gắn vào registry của luồng thuyết minh. Tool nhận câu hỏi và `poi_id` tùy chọn, loại các định danh và secret nhận diện được, từ chối ngữ cảnh riêng tư nhận diện được, rồi gửi câu hỏi công khai tới Gemini theo dạng `task: search result | query: …`. Dạng tài liệu hiện có là `title: … | text: …` và dùng cùng model 768 chiều. Truy vấn top 5 trên `narration_uc03_v1` áp dụng `destination_id` và `poi_id` khi có, để mở bộ lọc ngôn ngữ. Kết quả trả lại các filter đã dùng cùng đoạn bằng chứng, URL và span; khi không có hit, trạng thái là `no_evidence`.

Từ thư mục `apps/backend`, dùng lệnh dưới đây để kiểm retrieval bằng một câu hỏi công khai. Cần `GEMINI_API_KEY`, `QDRANT_URL` và `QDRANT_API_KEY` từ cấu hình backend, cùng collection đã nhập dữ liệu.

```sh
uv run --locked python -B -m scripts.retrieve_knowledge --destination da-lat --poi da-lat:poi:002 --query "When was Da Lat Railway Station built?"
```

## Câu trả lời

Generation mode `detailed` dùng timeout tối thiểu 30 giây mỗi attempt; mode `short` và checker giữ `AGENT_TIMEOUT_MS`. Chỉ timeout của bản sao factory generation thay đổi, token/model/provider/retry không đổi; deadline toàn job vẫn 180 giây. Khi generation timeout, kết quả `provider_unavailable` kèm `error_code="timeout"`, answer null, không được diễn giải là thiếu bằng chứng hoặc hết quota. Màn đọc và chat hiển thị thông báo quá thời gian chờ. Lỗi polling tiếp tục cùng job; kết quả terminal lỗi cho phép tạo lượt mới khi người dùng thử lại.

Kiểm chứng tích hợp mobile–HTTP–PostgreSQL và provider live: [PS2.2.6, 23/11/2026](../reports/2026-11-23-ps2.2.6-api-integration.md). Chạy từ `apps/mobile` bằng `bun run test:e2e:narration` với `TEST_DATABASE_URL` của schema/role test. Mặc định điều khiển dịch vụ ngoài để kiểm lỗi; đặt `NARRATION_E2E_LIVE=1` trong tiến trình test để dùng Gemini/Qdrant/model thật. Test host độc lập không bổ sung endpoint điều khiển vào API production.

`POST /api/narration` nhận JWT, `destination_id`, `question`, `language` (`auto`, `vi`, `en`), `preferred_language`, `mode` (`short`, `detailed`), `poi_id?` hoặc `poi_ids` (tối đa ba), `intent` (`auto`, `knowledge`) và `agent_session_id?`. Backend kiểm owner, trạng thái và điểm đến trước provider, rồi kiểm lại khi lưu hai message cùng citation. Các trạng thái kết quả là `completed`, `insufficient_evidence`, `provider_unavailable`, `generation_failed` và `needs_clarification`.

Mobile dùng `POST /api/narration/runs` và poll `GET /api/narration/runs/{run_id}?destination_id=...`; POST đồng bộ vẫn giữ cho caller cũ. Stage được cập nhật tại node thực sự chạy: resolving → retrieving → generating → checking_citation → responding; nhánh làm rõ có thể kết thúc sớm. Không phát bản nháp chưa kiểm chứng. `client_turn_id` giữ cùng lượt khi POST mất response; body khác với cùng ID bị 409. Mỗi session chỉ có một lượt đang chạy, tối đa hai lượt/user, 32 toàn process và 256 bản ghi; deadline 180 giây, kết quả hết hạn sau 15 phút. Jobs nằm trong process nên triển khai một worker hoặc sticky routing; restart mất job, UI báo lỗi và kiểm lịch sử trước khi gửi lại. Đây không phải hàng đợi bền vững.

LangGraph gửi câu hỏi, hướng dẫn hệ thống và các hit retrieval vào model. Bản nháp chứa từng khẳng định với một hoặc nhiều `chunk_ids` hỗ trợ. Backend đối chiếu ID với hit của lượt hiện tại rồi gọi model một lượt để kiểm từng khẳng định dựa trên các đoạn được trích dẫn. Backend ghép các ý đạt và lấy `doc_id`, `section`, URL, văn bản chunk trực tiếp từ hit. Không còn ý được hỗ trợ là thiếu bằng chứng; generation/checker không trả cấu trúc hợp lệ là `generation_failed`, có thể thử lại, không kết luận corpus thiếu dữ kiện. Câu hỏi khẩn cấp chỉ dùng nguồn hotline chính thức đã duyệt và kèm lời nhắc liên hệ cơ quan địa phương. Trace ghi các bước và mã lỗi đã che dữ liệu.

Từ `apps/backend`, kiểm luồng bằng câu hỏi công khai sau. Lệnh dùng cấu hình provider của backend, giữ trace trong bộ nhớ và chỉ đọc Qdrant.

```sh
uv run --locked python -B -m scripts.smoke_narration --destination da-lat --poi da-lat:poi:002 --language en --query "When was Da Lat Railway Station built?"
```

Prompt yêu cầu model trả lời trực tiếp từ ngữ cảnh, giữ dấu tên riêng tiếng Việt và dùng ngôn ngữ cùng chế độ ngắn/chi tiết được yêu cầu. Mỗi ý được giữ có citation dạng `[doc_id §section]` liên kết tới `source_url` của đoạn hỗ trợ.

## Giao diện hỏi đáp địa điểm

Theo D-26 cập nhật ngày 28/11/2026, tab **Hội thoại** mở danh sách phiên Đang hoạt động/Đã lưu trữ; tạo mới mở composer UC-03, mở lại phiên theo loại place_qa/trip_companion.
Composer UC-03 giữ hỏi tiếp, so sánh, chọn POI và quyền vị trí; luôn gửi `intent=knowledge`, kể cả khi phiên gắn trip, và không đọc dữ liệu chuyến đi.
Màn **Thuyết minh** mở từ Cẩm nang hoặc chi tiết POI trên lịch trình, gọi job narration khi bấm Tạo thuyết minh, có lựa chọn Ngắn/Chi tiết và Việt/Anh, nguồn từ response đã kiểm chứng, và Hỏi thêm mở cùng session.
Nội dung từng mode/ngôn ngữ được giữ riêng trong phiên màn hình; đổi lựa chọn không tự gọi model.
Lỗi GET cho phép kiểm tra lại cùng job, lỗi POST giữ client_turn_id.
Không phải tạo trip để hỏi kiến thức địa điểm.

Session chỉ được tạo khi gửi câu đầu tiên. Backend lưu cặp user/assistant với citation và metadata ngữ cảnh; mobile không gửi thêm message để lưu trùng. Mở lại phiên tải lịch sử có phân trang; phiên lưu trữ chỉ đọc. Đổi destination yêu cầu mở hội thoại mới. Nếu lịch sử tải lại lỗi sau khi có kết quả, chỉ tải lại lịch sử, không chạy generation lần nữa.

Resolver xác định tên POI từ catalog và tham chiếu như “nó”, “Chi tiết hơn”, “English please” từ metadata/câu hỏi user gần nhất trong đúng owner/session/destination. Đây là phân giải chủ đề có giới hạn, không phải bộ nhớ suy luận toàn bộ hội thoại. Không dùng câu trả lời model trước làm bằng chứng. Tên POI mới ghi đè phạm vi cũ; so sánh tối đa ba POI thực hiện retrieval top 5 cho từng POI rồi hợp nhất. Thiếu nguồn cho một nơi phải báo câu trả lời chưa đầy đủ. Tham chiếu mơ hồ trả lựa chọn xác nhận, không đoán. `auto` dựa dấu hiệu Việt/Anh sau khi loại tên riêng, có override và ngôn ngữ ưu tiên; không bảo đảm nhận diện mọi câu pha ngôn ngữ hoặc ngôn ngữ ngoài Việt/Anh.

UC-03 chỉ nhận câu hỏi kiến thức địa điểm. Service không lấy snapshot lịch trình, hồ sơ hay trạng thái hoàn tất của trip; không truyền trip_evidence hoặc tắt knowledge retrieval để trả lời lịch trình. Theo D-29 (Tasks 5–6), `PlaceQaGraph` đứng trước resolver và `NarrationGraph` để phân loại phạm vi (`knowledge` / `clarification` / `out_of_scope`, không có `greeting`/`thanks`): câu chào/cảm ơn/ngoài chủ đề trả thông báo phạm vi cố định mà không gọi RAG hay bộ nhớ, không ghi đè metadata POI trước đó. Với facts từ catalog POI (`opening_hours`, `ticket_price`), server chiếu bằng chứng theo trường qua `DestinationRegistry` và `data/sources/inventory.yaml`: chỉ công bố `source_type="poi_catalog"` khi nguồn đã `approved`, đúng `destination_id` và `extracted_fields`/`data_type` hỗ trợ đúng trường đó (`source_urls` chung không tự chứng minh giá/giờ; giá `null` hoặc giờ `null` giữ trạng thái `unverified`, không suy ra miễn phí hay đóng cửa). `CitationResponse` mở rộng tương thích ngược với `source_type="knowledge"|"poi_catalog"` cùng `evidence_id`, `field`, `source_id`, `source_label`, `verified_at`; mọi URL model tự viết, `chunk_id` không có trong evidence, hit sai `destination_id` hoặc nhãn backend chung chung đều bị loại bỏ. Companion không được gọi retrieve_knowledge ngoài quy định của D-29. Graph RAG, prompt sinh nội dung và citation checker giữ nguyên.

UI hiển thị stage từ job server; lỗi mạng tiếp tục kiểm job cũ, không tự tạo lượt mới.
Phân biệt thiếu bằng chứng, lỗi provider và lỗi generation/checker.
Mỗi nhãn nguồn mở riêng đoạn trích và URL HTTP(S) tương ứng từ response/history server; không mở scheme lạ.

Theo D-26 cập nhật ngày 29/11/2026, TTS chỉ chạy trên thiết bị hoặc trình duyệt trong màn **Thuyết minh**, đọc bản sao câu trả lời đã kiểm chứng sau khi bỏ marker trích dẫn và URL, bằng giọng đúng ngôn ngữ Việt/Anh.
Nội dung lấy từ cache không tự phát; giọng đọc dừng khi rời màn hình hoặc app chuyển về nền, và không tự phát khi app đã ở nền hoặc tab đang ẩn.
Không triển khai tự phát theo vị trí.
Nhập giọng nói trong **Hỏi đáp có nguồn** và **Hỏi về chuyến đi** chỉ điền bản nháp, không tự gửi.

Gợi ý POI gần người dùng là tùy chọn. Sau giải thích và đồng ý, Expo Location xin quyền foreground, xếp hạng POI trên thiết bị rồi chỉ giữ POI ID trong phiên. Tọa độ không gửi API narration, provider, log hay lưu bền vững. Người dùng xác nhận POI gợi ý; từ chối hoặc vị trí lỗi vẫn chọn thủ công được.

## Bằng chứng kiểm thử giao diện

Component tests: `apps/mobile/tests/NarrationChatScreen.test.tsx`, `narrationLocation.test.ts` và các ca điều hướng trong `ConversationScreens.test.tsx`. Playwright: `apps/mobile/e2e/narration-chat.spec.ts` chạy mobile/tablet qua generated HTTP client với API fixture kiểm soát cho câu trả lời/citation, cross-lingual, no-answer và provider unavailable/thử lại. Backend `tests/test_narration.py` kiểm citation checker, chặn nguồn không thuộc evidence và lỗi checker/quota bằng model/tool fixture. Kiểm tra với provider, Qdrant và database dùng chung thật thuộc cổng integration PS2.2.6, không được suy ra từ fixture.

## Kiểm chứng

Ngưỡng yêu cầu được đo theo từng địa điểm và toàn bộ tập: Recall@5 ≥0,8; 100% citation hợp lệ; 100% case không có đáp án được xử lý bằng lời báo thiếu thông tin; 100% đúng ngôn ngữ; 0 hit sai `destination_id`. Cần ghi ít nhất ba case truy xuất thất bại cùng nguyên nhân và thử cải tiến như hybrid search/rerank. Xem [eval](../quality/evaluation.md).

