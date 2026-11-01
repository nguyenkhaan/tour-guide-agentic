# PS1.1.8 — QA/Data, fault injection và eval

## Đã bàn giao

- Thêm mock HTTP deterministic cho weather: success, timeout, `429` và dữ liệu
  bất thường.
- Thêm mock booking có search, hold, confirm và cancel. Confirm/cancel trả
  `403 APPROVAL_REQUIRED` khi `approval_id` trống hoặc thiếu.
- Thêm `DestinationRegistry` đọc fixture và `WeatherTool` phát hiện dữ liệu
  weather bất thường là `untrusted_data`.
- Thêm fixture public có đủ `case_id`, `destination_id`, `input`, `expected`,
  `version`, `synthetic`; bao phủ Đà Lạt và Nha Trang. Tất cả record public là
  synthetic rõ ràng.
- Tách exact assertions vào `evals/gold/cases.json`. Gold record có `version`
  và `synthetic`; chỉ `scripts/run_eval.py` đọc gold để chấm kết quả.
- Thêm runner chạy một case và in JSON gồm `case_id`, `run_id`, `status`
  (`pass`/`fail`) và `latency_ms`.

## Kiểm chứng

Kiểm thử backend bao phủ registry, weather faults, weather tool, approval gate,
nhãn fixture, OpenAPI boundary và runner. Kết quả cuối: **15 tests pass**.

Chạy test từ `apps/backend`:

```powershell
& '..\\..\\.tools\\uv\\uv.exe' run --offline python -m unittest discover -s tests
```

Chạy một eval từ root repo:

```powershell
& '.\\.tools\\uv\\uv.exe' run --project apps\\backend --offline python scripts/run_eval.py --case-id weather-da-lat-success-v1
```

Mock chỉ là stand-in local synthetic; không khẳng định hành vi của nhà cung cấp
weather/booking thật.
