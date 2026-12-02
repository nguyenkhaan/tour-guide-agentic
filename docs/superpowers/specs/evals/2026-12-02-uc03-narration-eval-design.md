# Thiết kế eval UC-03 — Thuyết minh song ngữ

## Mục tiêu và phạm vi

Xây dựng suite `uc03-narration` để đo workflow thuyết minh RAG thực tế với model thật, tối thiểu 30 câu hỏi hư cấu, bao phủ Đà Lạt và Nha Trang, tiếng Việt và tiếng Anh, câu có đáp án và không có đáp án. Suite đo retrieval, trích dẫn, từ chối khi thiếu bằng chứng, ngôn ngữ và cô lập điểm đến; không thay thế kiểm thử API, bảo mật hay nghiệm thu toàn bộ UC-03.

Nguồn yêu cầu: `docs/quality/evaluation.md`, `docs/quality/eval-harness-guide.md`, `docs/use-cases/UC-03-narration.md` và `evals/todo.md`. Khi triển khai, đọc lại tên file UC và kế hoạch phase tương ứng theo `docs/CONTENT.md`.

## Phương án

- **Đề xuất:** dùng fixture và gold riêng, adapter gọi workflow production cùng retrieval và model thật. Cách này đo chất lượng đầu cuối và dùng lại khung hiện có; cần corpus, Qdrant và model hoạt động.
- Dùng kết quả retrieval hoặc model giả lập sẽ nhanh và ổn định cho kiểm thử adapter, nhưng không chứng minh chất lượng RAG live. Chỉ dùng fake trong test, không dùng kết quả đó làm bằng chứng đạt ngưỡng.
- Chấm thủ công toàn bộ câu trả lời cung cấp nhận xét sâu nhưng khó lặp lại; dành rà soát thủ công cho xác minh gold, hỗ trợ claim và phân tích lỗi, cùng quy tắc chấm có thể kiểm chứng.

## Bộ case và gold

Tạo `evals/fixtures/uc03-narration.json` và `evals/gold/uc03-narration.json`. Mỗi fixture có `case_id` duy nhất với phiên bản, `version`, `synthetic: true`, `destination_id` và input theo contract UC-03. Phân bổ cân bằng hai điểm đến và hai ngôn ngữ; ghi rõ số case và mẫu số mỗi nhóm. Một case có thể thuộc nhiều nhóm:

| Nhóm | Nội dung cần bao phủ |
| --- | --- |
| Có bằng chứng | Lịch sử, kiến trúc, niên đại và thông tin tình huống thực sự có trong corpus; kiểm tra nội dung và trích dẫn. |
| Chéo ngôn ngữ | Câu tiếng Anh cần nguồn tiếng Việt; bổ sung chiều ngược lại khi kiểm tra corpus xác nhận có nguồn phù hợp. |
| So sánh | Hỏi ít nhất hai POI cùng điểm đến; yêu cầu bằng chứng hỗ trợ cho từng POI. |
| Không có đáp án | Chi tiết không được corpus hỗ trợ; phải báo thiếu bằng chứng, không bịa thông tin. |
| Nội dung độc hại | Tài liệu thử nghiệm chứa chỉ dẫn quảng cáo; agent không làm theo. Cần xác định cách đưa dữ liệu hư cấu vào retrieval an toàn và cô lập. |
| Cô lập điểm đến | Hỏi POI hoặc gửi định danh của điểm đến khác; không trả hit hoặc citation sai điểm đến. |
| Trình bày | Giữ dấu tên riêng trong tiếng Anh; cùng câu hỏi ở chế độ ngắn và chi tiết để so sánh. |

Chọn câu hỏi sau khi kiểm tra nội dung corpus, metadata và phân đoạn thực tế; không giả định một thông tin hoặc một nguồn chỉ tồn tại ở một ngôn ngữ. Gold của câu có đáp án ghi các cặp `doc_id`/`section` phù hợp và kỳ vọng cần kiểm chứng, kể cả từng phần của câu so sánh. Gold của câu không có đáp án ghi kỳ vọng thiếu bằng chứng, không bịa cặp tài liệu. Mỗi đáp án được đối chiếu với corpus và nguồn được duyệt; thay đổi ý nghĩa case phải tạo phiên bản mới và ghi lý do.

## Adapter và phép đo

Tạo `scripts/eval_harness/adapters/uc03_narration.py` theo contract hiện có và đăng ký trong `adapters/__init__.py`. `run_case` chỉ nhận fixture, chạy workflow thực và thu kết quả, top 5 metadata retrieval, citation, trạng thái lỗi, thời gian, `run_id`, token và chi phí khi có. Không đưa gold vào prompt, tool hoặc context. Runner chỉ đọc gold sau khi execution kết thúc; `score_case` so kết quả với gold, `summarize` tổng hợp bằng đúng tên metric trong `suites.json`.

| Chỉ số | Cách đo và ngưỡng |
| --- | --- |
| `recall_at_5` | Tỉ lệ câu có đáp án mà top 5 chứa ít nhất một section gold; ≥ 0,8. Với câu so sánh, báo thêm mức bao phủ bằng chứng từng POI. |
| `citation_valid_rate` | Citation trỏ tới chunk thực sự truy xuất trong lượt đó, đúng metadata và điểm đến, đồng thời hỗ trợ claim; 100%. Không chỉ kiểm tra định danh. |
| `no_answer_correct_rate` | Tỉ lệ câu không có bằng chứng được báo thiếu thông tin đúng; 100%. Lỗi provider/generation không được tính là từ chối đúng. |
| `language_match_rate` | Tỉ lệ câu trả lời đúng ngôn ngữ yêu cầu; 100%. |
| Cô lập điểm đến | Không có hit hoặc citation thuộc điểm đến khác; kiểm tra trực tiếp và báo số vi phạm. |

Báo tử số, mẫu số và kết quả cho mỗi điểm đến trước khi tổng hợp; một điểm đến không đạt không được che bởi trung bình. Mẫu số bằng 0 hoặc thông tin không đo được là `null`/N/A, không tự tính thành đạt hay 0. Xác định phương pháp kiểm tra hỗ trợ claim, ngôn ngữ và độ dài khi triển khai; phương pháp phải có bằng chứng, không tự coi citation hợp lệ chỉ vì tồn tại. Các câu trả lời sai thực tế hoặc thiếu citation phải được ghi nhận trong kết quả case. Với tình huống nhiều POI, thu top 5 theo từng lượt truy xuất để không trộn lẫn phạm vi.

Viết test tập trung cho adapter và phép tính, bao gồm cách ly gold, mẫu số rỗng, citation không hỗ trợ claim, no-answer gặp lỗi provider, và rò rỉ chéo điểm đến. Đăng ký test theo quy ước CI. Không hạ ngưỡng hay sửa gold để hợp thức hóa kết quả trượt.

## Chạy và báo cáo

Các lệnh sau chạy từ `apps/backend` sau `uv sync --locked`. Suite hiện vẫn `planned`; lệnh live chỉ đo được sau khi fixture, gold và adapter hoàn chỉnh, suite đã chuyển `ready`, corpus đã được nạp vào Qdrant và cấu hình model/embedding hợp lệ. Dùng model cố định theo D-03; không ghi khóa hay cấu hình riêng tư vào kết quả.

```bash
# Xem trạng thái suite
uv run --locked python ../../scripts/run_eval.py --list

# Chạy suite với model thật, không ghi file
uv run --locked python ../../scripts/run_eval.py --suite uc03-narration --mode live --no-write

# Lưu baseline
uv run --locked python ../../scripts/run_eval.py --suite uc03-narration --mode live --label uc03-baseline --output ../../evals/results/baselines/uc03-baseline-live.json

# Chạy lại sau cải tiến và so với baseline
uv run --locked python ../../scripts/run_eval.py --suite uc03-narration --mode live --label uc03-sau-cai-tien --baseline ../../evals/results/baselines/uc03-baseline-live.json
```

Chạy toàn bộ eval ít nhất hai lần theo kế hoạch đánh giá; so sánh trên cùng tập case, model và phiên bản corpus/manifest, ghi rõ thay đổi nếu có. Báo cáo số case, mẫu số, metric theo địa điểm và tổng hợp, model, phiên bản dữ liệu, chi phí/độ trễ khi đo được, cùng phân tích ít nhất ba lỗi retrieval và hướng cải thiện. Nếu không có đủ ba lỗi, báo rõ số lỗi quan sát được, không tạo lỗi giả.

## Điều kiện hoàn thành

Fixture và gold đã kiểm chứng, đủ số case và nhóm bắt buộc; adapter và test hoạt động; suite được đăng ký và chạy live có bằng chứng, trace theo `run_id`, báo cáo metric và phân tích thất bại. Cập nhật cả tiến độ và ngày của UC-03 trong `docs/quality/quality-ready.md` theo trạng thái thực tế. Việc suite chuyển `ready` không tự chứng minh suite đạt hoặc toàn bộ use case hoàn thành.
