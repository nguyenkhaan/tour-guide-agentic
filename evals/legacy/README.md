# Eval cũ (legacy) — chỉ để tham khảo

Thư mục này chứa đề (`fixtures/`) và đáp án (`gold/`) có từ **trước** khung eval thống nhất (`evals/suites.json`).

**Bộ đề và đáp án này sẽ được làm lại.** Không đăng ký các file ở đây vào `evals/suites.json` và không dùng chúng làm số liệu chất lượng agent. Khi viết suite mới cho một UC, có thể đọc để tham khảo ý tưởng case, rồi viết lại theo định dạng mới trong `evals/fixtures/` và `evals/gold/` (xem [hướng dẫn khung eval](../../docs/quality/eval-harness-guide.md)).

Lý do làm lại:

- Eval UC-01 ở đây dùng kết quả trích **viết sẵn** trong `scripts/run_eval.py`, nên không đo model thật.
- Có hai bộ yêu cầu chuyến đi trùng mục đích (`trip_requests.json` và `uc01-trip-requests.json`).
- Chưa có đề cho UC-02, UC-03, UC-04, UC-06, UC-07 và các case tấn công.

Các file vẫn còn được dùng, **đừng xóa**:

| File | Ai đang dùng |
| --- | --- |
| `fixtures/destinations.json` | Backend: `FixtureDestinationRegistry` (dữ liệu cho mock thời tiết và mock đặt chỗ) |
| `fixtures/cases.json`, `gold/cases.json` | Lệnh cũ `scripts/run_eval.py --case-id`, test backend |
| `fixtures/uc01-trip-requests.json`, `gold/uc01-trip-requests.json` | Lệnh cũ `--case-id`, test backend |
| `fixtures/companion-cases.json`, `gold/companion-cases.json` | Lệnh cũ `--case-id`, test backend |
| `fixtures/trip_requests.json`, `gold/trip_requests.json` | Test backend `test_trip_profile_dtos` |

Chỉ xóa hoặc chuyển một file khi đã cập nhật hết những chỗ đang dùng nó.
