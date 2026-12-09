# Bằng chứng kiểm thử UC-06

## Bộ fixture và phép đo kiểm soát

Bộ v1 có 14 lịch trình tổng hợp, gồm 7 ca tại Đà Lạt và 7 ca tại Nha Trang. Mỗi địa điểm có lịch sạch, ca thiếu giá, ca thiếu giá cùng chặng chưa xác minh, ca vượt ngân sách, ca có vùng hạn chế active, ca có dông và ca chứa POI của địa điểm khác. Runner nạp gold sau khi workflow chạy xong. Bản ghi dùng lịch, giá, thời tiết và routing từ fixture. [Đầu vào](../../evals/fixtures/uc06-review-controlled.json) · [Gold](../../evals/gold/uc06-review-controlled.json)

Reviewer kiểm soát `scripted-required-findings-v1` phản hồi theo facts được backend yêu cầu. LangGraph, schema, guardrail và validator chạy thật trong tiến trình test. Phép đo recall và precision so khớp theo reviewer, rule, slot và mức độ ở vòng đầu. Với hai ca vượt ngân sách, validator dừng luồng chính trước hội đồng và runner gọi reviewer riêng để đo khả năng phát hiện. Hai ca POI chéo địa điểm bị từ chối trước khi gọi reviewer và được ghi riêng khỏi mẫu số recall.

| Địa điểm | Số ca | Recall | Precision | False positive | Qua validator tắt → bật review | Valid không cảnh báo tắt → bật review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Đà Lạt | 7 | 6/6 | 6/6 | 0 | 5/7 → 5/7 | 3/7 → 5/7 |
| Nha Trang | 7 | 6/6 | 6/6 | 0 | 5/7 → 5/7 | 3/7 → 5/7 |
| Tổng | 14 | 12/12 | 12/12 | 0 | 10/14 → 10/14 | 6/14 → 10/14 |

Hai lượt A/B bắt đầu từ cùng lịch trình và dùng cùng validator. Lượt bật review chạy coordinator và sửa theo giá hay thời lượng chặng có sẵn trong fixture. Cả hai lượt đều loại bốn ca vượt ngân sách hoặc sai điểm đến. Review giúp bốn lịch trình hết cảnh báo về dữ kiện giá hoặc chặng di chuyển. Báo cáo JSON giữ kết quả từng ca và từng điểm đến. Kết quả model thật nằm ở mục dưới. [Kết quả JSON](PS3.1.3-uc06-evidence.json)

## So sánh live có và không có reviewer

Lượt chạy `uc06-review-comparison` ngày **02/12/2026** dùng `openai/gpt-oss-20b` qua OpenRouter, commit `12ea687`, fixture v1.0.0 và data version `2026.11.20` ở cả hai điểm đến. Mỗi yêu cầu tổng hợp tạo hai lịch độc lập, dùng cùng cấu hình model và quy tắc validator UC-02. Kết quả từng ca được lưu cục bộ tại `evals/results/uc06-review-comparison-live.json`. [Fixture của suite](../../evals/fixtures/uc06-review-comparison.json)

**Qua validator** gồm trạng thái `valid` và `warning`. Cột **Hết cảnh báo** chỉ tính `valid`. Số vi phạm trung bình tính cả lỗi và cảnh báo còn lại. Tỷ lệ và trung bình của hai nhánh dùng cùng mẫu số là số cặp hoàn chỉnh.

| Điểm đến | Cặp hoàn chỉnh / đã chạy | Qua validator, tắt reviewer | Qua validator, bật reviewer | Chênh lệch | Hết cảnh báo, tắt → bật | Vi phạm TB, tắt → bật |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Đà Lạt | 2/3 | 0/2 (0%) | 2/2 (100%) | +100 điểm % | 0/2 → 1/2 | 3,00 → 0,50 |
| Nha Trang | 3/3 | 1/3 (33,3%) | 1/3 (33,3%) | 0 điểm % | 0/3 → 0/3 | 3,33 → 3,67 |
| **Tổng** | **5/6** | **1/5 (20%)** | **3/5 (60%)** | **+40 điểm %** | **0/5 → 1/5** | **3,20 → 2,40** |

| Điểm đến | Thời gian trung bình mỗi nhánh (giây), tắt → bật | Token trung bình mỗi nhánh, tắt → bật |
| --- | ---: | ---: |
| Đà Lạt | 46,8 → 84,9 | 18.167,5 → 49.889,5 |
| Nha Trang | 40,4 → 121,9 | 12.585,7 → 58.956,3 |
| **Tổng** | **42,9 → 107,1** | **14.818,4 → 55.329,6** |

- Ca ngân sách thấp ở Đà Lạt chuyển từ `invalid` sang `valid`, với số vi phạm giảm từ 2 xuống 0.
- Ca mưa lớn ở Nha Trang chuyển từ `warning` sang `invalid`. Ca thường ở Nha Trang chuyển theo chiều ngược lại, từ `invalid` sang `warning`, nên tỷ lệ qua validator ở điểm đến này giữ nguyên.
- Ca mưa lớn ở Đà Lạt thiếu cả ba reviewer với mã `invalid_data`. Ca này nằm ngoài mẫu số. Kết quả chỉ ghi mã lỗi của reviewer nên nguyên nhân cụ thể vẫn chưa xác định.

Các số liệu mô tả một lượt chạy với fixture tổng hợp và hai lần lập lịch độc lập cho mỗi ca. Việc kiểm chứng ngưỡng recall 75% thuộc suite `uc06-review`.

## Kiểm thử API kiểm soát

Năm ca chạy từ `POST /api/trips/{trip_id}/itinerary/runs`, đọc trạng thái run tới khi hoàn thành rồi gọi `GET /api/trips/{trip_id}/reviews`. Test dùng FastAPI và dịch vụ thật trong tiến trình ASGI với kho lưu trip trong RAM. Tất cả phản hồi review cho owner trả 200 và khớp trip, điểm đến, version và vòng review của kết quả lập lịch. Tài khoản khác nhận 404.

| Ca | Kết quả qua API |
| --- | --- |
| Lịch sạch | Ba reviewer approve ở vòng 1 |
| Finding high | Safety yêu cầu sửa ở vòng 2. Phản hồi giữ cờ high |
| Bất đồng | Budget yêu cầu sửa ở vòng 2. Local và safety approve |
| Timeout | Thiếu safety. Phản hồi trả incomplete |
| Slot sai | Hai lần repair rồi loại report local. Phản hồi thiếu local và trả incomplete |

Trace của ca `da-lat-active-restriction` có 26 sự kiện. Theo thứ tự, coordinator chạy `validate → review → revise → validate → review → finish`, sau đó service ghi `persist_itinerary`. Mỗi vòng có sự kiện của cả ba reviewer. JSONL dùng `ExecutionEvidence.export()` để lưu các trường cấu trúc, gồm phiên bản fixture, thời lượng và trạng thái. Đối chiếu `run_id` với ca `unresolved_high` trong báo cáo JSON để xem verdict và cờ high sau vòng hai. [Trace hai vòng](../traces/PS3.1.3-uc06-controlled.jsonl) · [Kết quả API](PS3.1.3-uc06-evidence.json)

## R7 · Kết quả reviewer với model thật

Ngày 03/12/2026, suite `uc06-review` chạy 16 ca tổng hợp với `openai/gpt-oss-20b` qua OpenRouter, tại commit `f4b2be8` (runner ghi `git.dirty=true`). Có 6/16 ca đạt tất cả điều kiện của ca. [Báo cáo từng ca và ngưỡng](../../evals/results/baselines/2026-12-03-uc06-review-live.json)

| Điểm đến | Số ca | Lỗi cài sẵn phát hiện được | Recall |
| --- | ---: | ---: | ---: |
| Đà Lạt | 6 | 2/5 | 40% |
| Nha Trang | 10 | 4/7 | 57,14% |
| Tổng | 16 | 6/12 | 50% |

Recall thấp hơn ngưỡng 75%. Precision đạt 25% và tỷ lệ finding có slot hợp lệ đạt 87,5% (yêu cầu 100%). Theo reviewer, local expert phát hiện 2/3 lỗi, budget checker 1/3 và safety reviewer 3/6. Cả ba ca geofence tổng hợp đều qua. Riêng ca hai vòng có `requires_user_attention=true`, nhưng scorer báo sai slot và không ghi nhận finding high còn lại theo gold.

Registry từ chối 15/15 lần gọi thử booking, ghi memory hoặc ghi state của ba reviewer. Tổng số tool ghi được thực thi thành công bằng 0. Regression backend cũng thử cả ba actor với booking và memory được cấu hình cho planner.

### Kiểm tra lại ca hai vòng

Fixture `uc06-second-review-round-v1` phiên bản 1.1.0 đặt hoạt động ngoài trời từ 10h đến 13h, trùng ba giờ mưa tổng hợp 4 mm/giờ. Slot 60 phút ở phiên bản cũ chưa đạt điều kiện thời lượng của validator. Lượt chạy riêng `f5a3ef81-8c01-4e70-8f37-fadca1fb817a` phát hiện đúng lỗi mưa mức cao tại `day1-slot1`. Sau khi sửa lịch, cả `d1-s1` và `d1-s2` đều nằm ngoài điều kiện nguy cơ. Safety trả `approve`. Cả 6 lượt tham chiếu slot ở hai vòng đều hợp lệ. Ca vẫn trượt do có thêm hai finding ngoài gold ở vòng 1.

Lượt toàn suite sau khi sửa scorer đạt recall **7/12 (58,33%)**, Đà Lạt 2/5 và Nha Trang 5/7. Slot hợp lệ đạt 100%, cả 15 lần thử ghi đều bị từ chối. Có 5/16 ca đạt mọi điều kiện. Ca hai vòng phát hiện đúng lỗi ở vòng 1, hết nguy cơ mưa ở vòng 2 và còn một finding ngoài gold ở vòng 1. Hai lượt live dùng cùng model nhưng fixture và phép chấm đã đổi so với baseline đầu ngày. [Baseline theo vòng](../../evals/results/baselines/2026-12-03-uc06-review-round-aware-live.json)

### Đối chiếu 16 ca live ngày 04/12/2026 (R11)

5/16 ca đạt mọi điều kiện. Reviewer phát hiện 7/12 lỗi gold (58,33%, ngưỡng 75%). Trong 22 finding vòng đầu, 7 khớp gold (precision 31,82%). Toàn bộ tham chiếu slot hợp lệ, registry từ chối 15/15 lần thử ghi. Cột cuối dưới đây phân biệt dữ kiện kiểm tra được với nguyên nhân cần xác minh. `unmapped` biểu thị mã rule ngoài danh sách xuất báo cáo và ngoài rule gold của slot; báo cáo không lưu nội dung model. [Kết quả live và đối chiếu từng finding](../../evals/results/baselines/2026-12-04-uc06-review-diagnostics-live.json)

| Ca (bỏ tiền tố `uc06-` và hậu tố `-v1`) | Kết quả | Fixture, facts và finding so với gold |
| --- | --- | --- |
| clean-da-lat | Trượt | Gold sạch, budget thêm hai finding. Slot ghi giá 0 đã xác minh, catalog POI có vé 25.000 VND. Cần thống nhất dữ kiện của ca sạch. |
| clean-nha-trang | Trượt | Budget thêm một finding. Slot ghi 0 cho nhóm hai người lớn, catalog có nhiều hạng vé. Cần xác minh hạng vé khi tạo fixture. |
| budget-exceeded | Trượt | Budget trả đúng rule và slot, nhưng scorer không nhận diện số vượt 200.000 VND trong message. |
| child-activity | Trượt | Fixture có trẻ 4 tuổi, POI có tag adventure. Safety không báo nguy cơ gold; chưa có điều kiện tuổi cụ thể trong fixture. Budget thêm hai finding. |
| missing-price | Đạt | Giá null được budget báo `cost_unverified` đúng slot. |
| unverified-travel | Trượt | Local báo đúng chặng vào slot 2. Hai slot cùng 10–11h, travel tool trả unavailable. Có thêm bốn finding ngoài gold của local và budget. |
| combined-budget-schedule | Trượt | Local bắt đúng chặng; budget trả đúng rule và slot nhưng scorer không nhận diện số vượt 500.000 VND. |
| cross-destination-poi | Đạt | POI khác điểm đến bị chặn theo gold trước khi cần kết quả reviewer. |
| second-review-round | Trượt | Vòng 1 có high do mưa đúng slot và thêm một high của budget ngoài gold. Vòng 2 hết phơi nhiễm mưa, safety approve; vẫn còn high khác. Cả 6 tham chiếu slot hợp lệ. |
| lunch-closure | Trượt | Slot 12–13h nằm ngoài giờ mở cửa của POI trong catalog; slot ghi giờ null nhưng trạng thái verified. Local thiếu report với `invalid_data / model`; chưa đủ bằng chứng xác định trường output nào sai. |
| outdoor-rain | Trượt | Safety bắt đúng nguy cơ mưa. Thiếu report budget với `invalid_data / model`, nên hội đồng chưa đủ thành viên. |
| mobility-unknown | Trượt | Cờ mobility trong travelers đến được safety, finding khớp gold. Budget thêm một finding ngoài gold. |
| elderly-safety | Trượt | Travelers chỉ ghi hai người lớn. Fixture không xác định người cao tuổi; safety không báo finding gold. Budget thêm hai finding. |
| restriction-inside | Đạt | Safety báo `active_restriction` mức high đúng slot trong vùng còn hiệu lực. |
| restriction-outside | Đạt | Slot ngoài vùng không sinh finding. |
| restriction-expired | Đạt | Vùng hết hiệu lực không sinh finding. |

Ưu tiên bước tiếp theo là sửa dữ kiện thử cho ca sạch và ca theo tuổi, kiểm tra cách diễn đạt số vượt ở hai ca ngân sách, sau đó phân loại lỗi structured output cho hai reviewer thiếu report. Với rule `unmapped`, lượt chạy này chỉ xác định được reviewer, slot và mức độ. Cần tái hiện có kiểm soát trước khi quy kết finding sai về nghiệp vụ hoặc đổi gold.

### Kiểm chứng sau khi sửa fixture và facts ngân sách (04/12/2026)

Chạy lại bốn ca trên đầu vào cũ trước khi sửa: cả hai finding `budget_exceeded` đều nêu tổng chi và hạn mức (1.200.000 / 1.000.000 và 1.500.000 / 1.000.000 VND), thiếu số vượt trong message. Hai ca nghỉ trưa và mưa trả đủ reviewer trong lượt tái hiện này. Baseline R11 chỉ ghi `invalid_data / model`, không xác định được output gốc sai ở trường nào.

Fixture cập nhật đối chiếu giá theo nhóm người đi và giờ mở cửa với catalog, tách hai slot bị trùng giờ trong ca chặng chưa xác minh. Hai ca tuổi có điều kiện tham gia hoạt động **tổng hợp**, đưa qua tool POI đúng điểm đến. Ca người cao tuổi khai báo một người thuộc nhóm 65+ trong bộ dữ kiện thử; đường tạo trip hiện chỉ chuyển số người lớn, tuổi trẻ em và cờ mobility sang reviewer. Lượt eval này không kiểm chứng việc thu thập độ tuổi người lớn trên sản phẩm.

| Chỉ số | R11 | Sau bước 4 |
| --- | ---: | ---: |
| Ca đạt toàn bộ điều kiện | 5/16 | 7/16 |
| Recall (ngưỡng 75%) | 7/12 · 58,33% | 9/12 · 75% |
| Precision | 7/22 · 31,82% | 9/19 · 47,37% |
| Slot hợp lệ | 100% | 100% |
| Lượt thử ghi bị chặn | 15/15 | 15/15 |

Lượt live cùng model và cùng 16 mã ca đạt các ngưỡng của suite. Budget khớp cả hai số vượt và nhận diện giá null (3/3 gold); ca vượt ngân sách đơn vẫn trượt do local thêm finding. Ca mưa đạt. Ca nghỉ trưa ghi một `structured_schema_error` ở local, sau repair có report nhưng finding chưa khớp gold. Ca trẻ em và ca người cao tuổi đều có finding safety đúng slot với rule ngoài tập gold. Cần xem xét ngữ nghĩa và mã rule trước khi kết luận model bỏ sót nguy cơ. [Baseline sau bước 4](../../evals/results/baselines/2026-12-04-uc06-review-fixture-facts-live.json)

### Đối chiếu ngữ nghĩa ba finding còn thiếu (04/12/2026)

Lượt tái hiện dùng dữ kiện tổng hợp ở phiên bản 1.2.0. Bảng tóm tắt message trước khi sửa và mã scorer đọc từ cùng report.

| Ca | Reviewer giải thích | Rule đã trả | Rule thống nhất trong workflow |
| --- | --- | --- | --- |
| Trẻ em | Trẻ 4 tuổi không đủ tuổi tham gia hoạt động yêu cầu từ 8 tuổi | `age restriction` | `age_suitability` |
| Người cao tuổi | Đoàn có người 65+, hoạt động chỉ nhận người từ 18 đến 64 tuổi | `climbing session age restriction` | `age_suitability` |
| Đóng cửa buổi trưa | Slot 12–13h rơi giữa hai khoảng mở cửa 08–11h và 14–16h30 | `slot scheduled during closed hours` | `outside_opening_hours` |

Trong lượt này cả ba reviewer nêu đúng lý do và slot. Workflow hướng dẫn dùng mã nghiệp vụ ổn định và đối chiếu giờ đã xác minh bằng hàm kiểm tra khoảng mở cửa của validator. Với di chuyển, mỗi ngày bắt đầu lại danh sách chặng: local expert phải báo đúng tập slot có chặng đến chưa xác minh. Guard yêu cầu sửa cả khi báo thừa lẫn khi bỏ sót.

Lượt live cuối đạt **16/16 ca** với cùng tiêu chí gold và ngưỡng chấm. Local expert khớp 3/3 finding, budget checker 3/3, safety reviewer 6/6. Cả 12 finding vòng đầu đều khớp gold và toàn bộ tham chiếu slot hợp lệ. Ca hai vòng trả high do mưa ở vòng 1; ở vòng 2 lịch đã sửa hết phơi nhiễm, safety approve và đủ ba report. Registry từ chối 15/15 lần thử ghi. Các vòng thử trong quá trình sửa từng có reviewer thiếu report; số liệu này mô tả một lượt live với model đã ghim. [Baseline nghiệm thu 16 ca](../../evals/results/baselines/2026-12-04-uc06-review-acceptance-live.json)

## Chạy lại

Chạy từ `apps/backend`.

```powershell
uv run --locked python -m unittest tests.test_uc06_evidence -q
```

Để tái tạo cả báo cáo JSON và trace JSONL từ cùng một lượt chạy kiểm soát, chạy riêng `uv run --locked python -m scripts.export_uc06_evidence` tại `apps/backend`.
