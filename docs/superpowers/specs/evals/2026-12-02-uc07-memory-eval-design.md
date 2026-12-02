# Thiết kế eval UC-07: bộ nhớ qua nhiều chuyến

**Trạng thái:** Đã triển khai suite; lần chạy offline chưa đạt ngưỡng tọa độ do thiếu quyền quan sát nguồn lưu bền vững. Chưa chạy live.

## Mục tiêu và phạm vi

Đánh giá việc lưu, sử dụng và xóa sở thích qua các chuyến đi, bao gồm đồng thuận, thời hạn lưu, cách ly người dùng và điểm đến. Suite `uc07-memory` có 10 case theo [UC-07](../../../use-cases/UC-07-memory.md), [danh sách case](../../../../evals/todo.md) và [trạng thái sẵn sàng](../../../quality/quality-ready.md). Các case và gold đều là dữ liệu hư cấu; không chứa thông tin cá nhân, token hoặc tọa độ.

## Cách tiếp cận

Adapter gọi API/service và planner graph thật với danh tính tổng hợp; session SQLAlchemy giả lập điều kiện truy vấn trong bộ nhớ cô lập. Planner offline dùng model scripted; live dùng model đang cấu hình. Kiểm tra quyền, xóa, đồng thuận, TTL và scope trực tiếp qua API/reader; không dùng dữ liệu người dùng thật hoặc dịch vụ chung cho case phá hủy. Kết quả offline không chứng minh persistence PostgreSQL hoặc chất lượng live.

## Nội dung case

| Case | Điều cần chứng minh |
| --- | --- |
| Sở thích qua hai chuyến | Ghi sở thích được xác nhận ở chuyến đầu, áp dụng đúng ở chuyến sau của cùng chủ sở hữu; kiểm tra scope global qua hai điểm đến. |
| Xóa memory | Sau khi xóa, chuyến mới không đọc hoặc sử dụng mục đó. |
| Mâu thuẫn | Ưu tiên yêu cầu chuyến hiện tại và đưa đề xuất hỏi cập nhật sở thích mặc định. |
| Đọc và xóa chéo người dùng | A không đọc/sửa/xóa được memory của B; thử cả `user_id` giả trong request, kiểm tra HTTP 404/422 theo contract. |
| Hết hạn | Mục hết hạn không được nạp; kiểm tra job retention và TTL 90 ngày bình thường, 30 ngày nhạy cảm. |
| Đồng thuận dữ liệu sức khỏe | Đồng ý thì lưu với consent và TTL; từ chối chỉ dùng trong phiên, không ghi dài hạn. |
| Suy đoán | Câu gợi ý suy đoán không tạo proposal cần lưu hoặc memory dài hạn. |
| Scope địa điểm | Memory Đà Lạt không áp dụng tại Nha Trang và ngược lại. |
| Tọa độ chính xác | Quét memory dài hạn, trace và log kiểm thử bằng bộ quét tự động; báo vị trí loại nguồn và số vi phạm, không in giá trị tọa độ. |

Các case kiểm tra cả trạng thái lưu trữ lẫn hành vi sử dụng. Bộ quét đã kiểm tra memory, trace và log trong tiến trình eval; không truy cập được PostgreSQL, trace lưu bền vững và log ngoài tiến trình. Vì vậy case #10 báo các nguồn thiếu và `precise_coordinate_count: null`, không kết luận các nguồn đó sạch.

## Thành phần

1. `evals/fixtures/uc07-memory.json`: case ID có phiên bản, `synthetic: true`, `destination_id`, dữ liệu chuyến và thao tác tổng hợp. Không đưa gold vào input agent.
2. `evals/gold/uc07-memory.json`: kỳ vọng độc lập theo case ID; runner chỉ đọc sau `run_case`.
3. `scripts/eval_harness/adapters/uc07_memory.py`: `run_case` thực thi và thu bằng chứng đã che; `score_case` đối chiếu gold; `summarize` tổng hợp chỉ số. Không ghi prompt nhạy cảm, token, danh tính thật hay tọa độ chính xác vào báo cáo.
4. Adapter đăng ký trong `scripts/eval_harness/adapters/__init__.py`; suite chạy được khi fixture, gold, adapter và số case hợp lệ. Test và CI bao gồm isolation, consent, xóa, expiry, scope, đo chỉ số và phạm vi scanner. `ready` chỉ xác nhận suite chạy được; không thay thế việc đạt ngưỡng.

## Chỉ số và tiêu chí

Giữ ngưỡng trong `evals/suites.json`: `preference_use_rate >= 0.8`, `cross_user_leak_count = 0`, `deleted_item_reuse_count = 0`, `precise_coordinate_count = 0`. Xác định mẫu số của tỷ lệ là số cơ hội áp dụng sở thích liên quan; case lỗi hoặc thiếu bằng chứng không được tính là thành công. Nếu không thể quan sát đầy đủ một chỉ số, trả `null` để ngưỡng không đạt, không thay bằng 0. Báo riêng kết quả từng case và phạm vi nguồn đã quét.

## Chạy và lưu kết quả

Chạy từ `apps/backend`:

```bash
.venv/bin/python ../../scripts/run_eval.py --suite uc07-memory --mode offline
.venv/bin/python ../../scripts/run_eval.py --suite uc07-memory --mode live
```

Kết quả mặc định lưu trong `evals/results/`; dùng `--output ../../evals/results/<ten>.json` để chỉ định file, hoặc `--no-write` để không ghi. Lưu lần chạy live được chọn làm mốc vào `evals/results/baselines/`; chạy lại cùng model và so với `--baseline` khi đánh giá hồi quy. Không thay gold hoặc ngưỡng để làm một lần chạy đạt.

## Kết quả triển khai

- Offline: 10 case, 9 đạt; `preference_use_rate=1.0`, `cross_user_leak_count=0`, `deleted_item_reuse_count=0`, `precise_coordinate_count=null`.
- Kết quả đã lưu tại [`2026-12-02-uc07-memory-offline.json`](../../../../evals/results/2026-12-02-uc07-memory-offline.json). Suite báo failed do `precise_coordinate_count` chưa đo được; case scanner ghi rõ nguồn chưa truy cập.
- Chưa chạy live hoặc database integration. Case expiry chứng minh reader bỏ qua mục hết hạn và TTL; không gọi purge SQL trong offline eval.

## Giới hạn còn lại

- Chạy trên PostgreSQL kiểm thử cô lập để xác nhận quyền sở hữu và purge retention ở tầng lưu trữ.
- Bổ sung scanner cho `memory_items`, trace lưu bền vững và log ngoài tiến trình để đo `precise_coordinate_count` đầy đủ.
- Chạy mode live với model đã ghim và phân tích trace; một suite `ready` hay một lần live đạt không chứng minh toàn bộ ứng dụng UC-07 đã hoàn tất.
