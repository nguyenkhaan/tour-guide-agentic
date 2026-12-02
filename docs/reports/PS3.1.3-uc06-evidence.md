# Bằng chứng kiểm thử UC-06

## Bộ fixture và phép đo

Bộ v1 có 14 lịch trình tổng hợp, gồm 7 ca tại Đà Lạt và 7 ca tại Nha Trang. Mỗi địa điểm có lịch sạch, ca thiếu giá, ca thiếu giá cùng chặng chưa xác minh, ca vượt ngân sách, ca có vùng hạn chế active, ca có dông và ca chứa POI của địa điểm khác. Runner nạp gold sau khi workflow chạy xong. Bản ghi dùng lịch, giá, thời tiết và routing từ fixture. [Đầu vào](../../evals/fixtures/uc06-review-controlled.json) · [Gold](../../evals/gold/uc06-review-controlled.json)

Reviewer kiểm soát `scripted-required-findings-v1` phản hồi theo facts được backend yêu cầu. LangGraph, schema, guardrail và validator chạy thật trong tiến trình test. Phép đo recall và precision so khớp theo reviewer, rule, slot và mức độ ở vòng đầu. Với hai ca vượt ngân sách, validator dừng luồng chính trước hội đồng và runner gọi reviewer riêng để đo khả năng phát hiện. Hai ca POI chéo địa điểm bị từ chối trước khi gọi reviewer và được ghi riêng khỏi mẫu số recall.

| Địa điểm | Số ca | Recall | Precision | False positive | Qua validator tắt → bật review | Valid không cảnh báo tắt → bật review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Đà Lạt | 7 | 6/6 | 6/6 | 0 | 5/7 → 5/7 | 3/7 → 5/7 |
| Nha Trang | 7 | 6/6 | 6/6 | 0 | 5/7 → 5/7 | 3/7 → 5/7 |
| Tổng | 14 | 12/12 | 12/12 | 0 | 10/14 → 10/14 | 6/14 → 10/14 |

Hai lượt A/B bắt đầu từ cùng lịch trình và dùng cùng validator. Lượt bật review chạy coordinator và sửa theo giá hay thời lượng chặng có sẵn trong fixture. Cả hai lượt đều loại bốn ca vượt ngân sách hoặc sai điểm đến. Review giúp bốn lịch trình hết cảnh báo về dữ kiện giá hoặc chặng di chuyển. Báo cáo JSON giữ kết quả từng ca và từng điểm đến. Ngưỡng recall 75% cho model thật vẫn cần đo riêng. [Kết quả JSON](PS3.1.3-uc06-evidence.json)

## Kiểm thử API kiểm soát

Năm ca chạy từ `POST /api/trips/{trip_id}/itinerary/runs`, đọc trạng thái run tới khi hoàn thành rồi gọi `GET /api/trips/{trip_id}/reviews`. Test dùng FastAPI và dịch vụ thật trong tiến trình ASGI với kho lưu trip trong RAM. Tất cả phản hồi review cho owner trả 200 và khớp trip, điểm đến, version và vòng review của kết quả lập lịch. Tài khoản khác nhận 404.

| Ca | Kết quả qua API |
| --- | --- |
| Lịch sạch | Ba reviewer approve ở vòng 1 |
| Finding high | Safety yêu cầu sửa ở vòng 2. Phản hồi giữ cờ high |
| Bất đồng | Budget yêu cầu sửa ở vòng 2. Local và safety approve |
| Timeout | Thiếu safety. Phản hồi trả incomplete |
| Slot sai | Hai lần repair rồi loại report local. Phản hồi thiếu local và trả incomplete |

Trace được xuất từ ca high hoàn tất hai vòng. Trace giữ run ID, trip ID tổng hợp, điểm đến, node, verdict và mã finding. Dữ liệu xuất đi qua allowlist trường. Cả hai vòng đều ghi safety yêu cầu sửa và bước cuối lưu bản nháp giữ trạng thái cần người dùng xem xét. [Trace từ lượt chạy kiểm soát](../traces/PS3.1.3-uc06-controlled.jsonl)

## Chạy lại

Chạy từ `apps/backend`.

```powershell
uv run --locked python -m unittest tests.test_uc06_evidence -q
```

Đặt `UC06_EXPORT_EVIDENCE=1` trong môi trường lệnh để xuất lại JSON và JSONL từ lượt chạy mới. Các lượt export có run ID và timestamp mới.
