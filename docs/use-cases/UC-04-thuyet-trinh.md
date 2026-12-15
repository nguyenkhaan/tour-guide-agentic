# UC-04 — Xử lý sự cố, Checkpoint, Compaction và Resume

> Tài liệu ôn nhanh để thuyết trình. Nguồn: `docs/use-cases/UC-04-incident.md`, `apps/backend/src/modules/trip/incident_service.py`, `apps/backend/src/agentic/workflows/trip/incident.py`, `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx`.

---

## 1. Tổng quan chức năng và luồng xử lý

### UC-04 giải quyết chuyện gì?

Đang đi chơi thì trời mưa, quán đóng cửa, bị trễ giờ hay đơn giản là mệt. Người dùng báo sự cố, app đưa ra 1–3 phương án sửa lịch. Lịch chỉ thay đổi khi người dùng bấm xác nhận. Nếu tắt app giữa chừng, mở lại vẫn thấy đúng các phương án đang chờ.

### Chức năng hiện có

| Chức năng                                                                                                                         | Ở đâu                                                   |
| ----------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| Nút **Báo sự cố** từ Trang chủ và màn Lịch trình                                                                    | Mobile                                                     |
| Chọn loại sự cố: `delay` (trễ giờ), `fatigue` (mệt), `poi_closed` (đóng cửa), `heavy_rain` (mưa lớn), `other` | Mobile, bước 1                                           |
| Chọn ngày và hoạt động bị ảnh hưởng                                                                                       | Mobile, bước 2                                           |
| Sinh 1–3 phương án, mỗi phương án có `cost_delta_vnd`, `requires_booking_change`, trạng thái thời tiết             | `POST /api/trips/{id}/incident/report`                   |
| Khôi phục quyết định đang chờ khi mở lại                                                                                   | `GET .../incident/pending`, `POST .../incident/resume` |
| Xác nhận phương án, cập nhật lịch nguyên tử                                                                               | `POST .../incident/choose`                               |
| Checkpoint trước và sau khi lập lại kế hoạch                                                                                 | LangGraph `run_incident_workflow`                        |
| Nén ngữ cảnh (compaction) khi prompt dài                                                                                        | `PlannerCompaction` (D-13)                               |
| Ghi trace cho từng phương án được giữ hoặc bị loại                                                                       | node `incident_option_check`                             |

### Luồng xử lý

**1. Báo sự cố** (`report`)

- Mobile gửi `expected_version`, `incident_type`, `affected_slot_ids`. `user_id` lấy từ JWT.
- Backend kiểm tra trước, sai thì trả lỗi ngay và không ghi gì:
  - `version` lệch hoặc đang có quyết định chờ → `409`
  - slot không tồn tại → `422`
  - slot đã hoàn thành hoặc đã đặt chỗ → `409`
  - lịch gốc có lỗi không sửa được ở ngày giữ nguyên → `409 "Saved itinerary must be re-optimized before reporting"`, mobile gợi ý **Tối ưu lại lịch trình**
  - thiếu `AGENT_CONTEXT_WINDOW_TOKENS` → `503`
- Graph LangGraph gồm 2 node:
  1. `checkpoint`: lưu trạng thái `incident_before_replan`, tăng `version`.
  2. `propose`: sinh phương án rồi lưu `pending_decision` kèm checkpoint `incident_awaiting_user`.

**2. Sinh phương án** (trong `propose`)

- **Phương án từ model**: gọi planner một lần (tối đa 4 vòng tự kiểm tra), tìm POI thay thế trong cùng `destination_id`. Nếu prompt chạm 75% budget thì phần lịch sử được thay bằng bản tóm tắt 5 mục: `goal`, `constraints`, `completed_slots`, `current_status`, `open_issues_next_steps`.
- **Phương án tất định**: bỏ bớt hoạt động bị ảnh hưởng, không gọi model, nên vẫn có kết quả khi model timeout.
- Mỗi phương án chạy lại validator của UC-02 và kiểm tra xem đã thật sự xử lý sự cố chưa (ví dụ mưa thì không còn hoạt động ngoài trời trùng giờ). Phương án trùng nhau hoặc trùng lịch cũ bị loại.
- Slot đã hoàn thành và slot đã đặt chỗ luôn giữ nguyên.

**3. Chờ người dùng và resume**

- `pending_decision` được lưu trong `trip_states`, session DB đóng lại trong lúc chờ.
- Khi mở lại màn, mobile gọi `resumeIncident`. Nếu `status = "awaiting_user"` thì nhảy thẳng tới bước chọn phương án. Không sinh lại, không nhân bản slot.

**4. Xác nhận** (`choose`)

- Mobile gửi `decision_id`, `option_id`, `expected_version`.
- Backend kiểm tra OCC: version phải khớp, decision phải đúng. Phương án vẫn phải hợp lệ, cùng điểm đến, không đụng booking và giữ nguyên slot được bảo vệ.
- Hợp lệ thì thay lịch, xóa `pending_decision`, ghi checkpoint `incident_choose`. Hai request gửi cùng lúc thì chỉ một cái thành công, cái còn lại nhận `409`.

```text
Mobile                         FastAPI                         LangGraph / DB
  |-- report (type, slots) ---->| kiểm tra version, slot, lịch gốc
  |                             |-- checkpoint ---------------->| incident_before_replan (v+1)
  |                             |-- planner + fallback -------->| validator UC-02, compaction nếu cần
  |                             |-- lưu pending_decision ------>| incident_awaiting_user (v+2)
  |<-- 1–3 phương án -----------|
  |   (tắt app / mất mạng)
  |-- resume ------------------>| đọc pending_decision
  |<-- đúng phương án cũ -------|
  |-- choose (option, version)->| OCC + kiểm tra lại
  |                             |-- cập nhật lịch ------------->| incident_choose (v+3)
  |<-- trip mới ----------------|
```

### Tiêu chí đánh giá (suite `uc04-incident`)

- Resume đúng 100% sau 1 lần và 2 lần ngắt liên tiếp, không trùng slot.
- Giữ nguyên 100% slot đã hoàn thành.
- ≥85% phương án qua validator UC-02, trên bộ ≥8 kịch bản.
- Compaction đủ 5 mục, trace có `tokens_before`, `tokens_after`, `summary_ref`.
- Không có POI của điểm đến khác trong phương án.

Lệnh chạy: `apps/backend/.venv/bin/python scripts/run_eval.py --uc UC-04`

---

## 2. Đề cương slide

### Slide 1 — Khi chuyến đi không theo kế hoạch

- Bối cảnh: mưa lớn ở Đà Lạt, điểm tham quan đóng cửa, trễ 2 tiếng, mệt
- Mục tiêu: sửa lịch nhanh, không phá phần đã đi và đã đặt chỗ
- Người dùng luôn là người quyết định cuối cùng

*Hình:* ảnh chụp màn chọn loại sự cố (5 ô icon).

### Slide 2 — Luồng xử lý

- Báo sự cố → checkpoint → sinh 1–3 phương án → chờ người dùng → xác nhận
- Hai nguồn phương án: planner (model) và phương án giảm hoạt động (tất định)
- Validator UC-02 chạy lại trên từng phương án

*Hình:* sơ đồ tuần tự Mobile → FastAPI → LangGraph/DB như ở Section 1.

### Slide 3 — Compaction khi phiên dài

- Ngưỡng: 75% `effective_prompt_budget`, chừa ≥2.000 token cho đầu ra
- Tóm tắt 5 mục bắt buộc thay cho lịch sử dài
- Che dữ liệu riêng tư: chỉ ghi số trẻ em, không ghi nội dung ghi chú di chuyển

*Hình:* hai khối prompt trước/sau nén, ghi `tokens_before` và `tokens_after`.

### Slide 5 — Kiểm thử và kết quả

- Suite `uc04-incident` với các kịch bản: mưa, đóng cửa, trễ, mệt, ngắt kết nối, request đồng thời, model timeout
- Các ngưỡng: resume 100%, giữ slot 100%, validator ≥85%
- Trace đã che dữ liệu: `docs/traces/UC-04-incident.jsonl`

*Hình:* bảng kết quả eval (lấy từ lần chạy mới nhất) + một đoạn trace.

---

## 3. Kịch bản thuyết trình và demo

**[Slide 1]**

> Phần của mình là UC-04, tức là xử lý khi chuyến đi có sự cố. Lên lịch xong thì dễ, nhưng đi thực tế thì kiểu gì cũng có chuyện: đang ở Đà Lạt thì mưa to, tới nơi thì quán đóng cửa, hoặc đi cả buổi sáng rồi mệt không muốn đi nữa. UC-04 giúp người dùng sửa lịch ngay lúc đó, mà không làm hỏng mấy phần đã đi hay đã đặt chỗ.

**[Slide 2]**

> Luồng khá đơn giản. Người dùng chọn loại sự cố và chọn hoạt động bị ảnh hưởng. Backend lưu checkpoint trước, rồi mới đi tìm phương án.
>
> Phương án đến từ hai nguồn. Một là planner dùng model, tìm điểm thay thế trong cùng thành phố, ví dụ mưa thì đổi sang bảo tàng trong nhà. Hai là một phương án tính sẵn bằng code, chỉ bỏ bớt hoạt động bị ảnh hưởng. Cái thứ hai không phụ thuộc model, nên dù model timeout thì người dùng vẫn có ít nhất một lựa chọn.
>
> Phương án nào cũng phải qua lại validator của UC-02. Không qua thì bị loại, và lý do loại được ghi vào trace.

**[Slide 3]**

> Phiên dùng lâu thì prompt gửi cho model sẽ dài ra. Khi chạm 75% ngân sách token, hệ thống tự tóm tắt phần lịch sử thành 5 mục: mục tiêu, ràng buộc, các slot đã xong, trạng thái hiện tại, và việc còn dang dở. Bản tóm tắt cũng che bớt thông tin riêng tư, chỉ ghi có mấy trẻ em chứ không ghi tuổi.

**[Demo]**

> Giờ mình demo thử nhé.

1. *Mở một chuyến đi Đà Lạt đã có lịch, bấm **Báo sự cố**.*
   > Đây là màn báo sự cố, có 5 loại. Mình chọn **Thời tiết xấu**.
   >
2. *Bấm **Tiếp tục**, chọn ngày và một hoạt động ngoài trời buổi chiều.*
   > Giả sử chiều nay mưa, mình chọn hoạt động ngoài trời bị ảnh hưởng. Mấy slot đã hoàn thành thì không chọn được.
   >
3. *Bấm **Tìm phương án điều chỉnh**, chờ kết quả.*
   > Backend đang lưu checkpoint rồi gọi planner. Đây, có mấy phương án. Mỗi cái có chênh lệch chi phí, có ghi phương án có đụng tới booking hay không, và ngày nào chưa có dự báo thời tiết thì ghi rõ là chưa xác minh.
   >
4. *Tắt hẳn app, mở lại, vào lại màn **Báo sự cố**.*
   > Giờ mình thử tắt app giữa chừng, coi như mất mạng. Mở lại thì app nhảy thẳng tới bước chọn phương án, vẫn đúng mấy phương án lúc nãy. Đây là phần resume.
   >
5. *Chọn một phương án → **Tiếp tục** → **Xác nhận phương án**.*
   > Lịch chỉ đổi khi mình bấm xác nhận. Xong rồi, màn hình báo đã cập nhật lịch trình.
   >
6. *Bấm **Xem lịch trình**.*
   > Quay lại lịch thì thấy hoạt động ngoài trời đã được thay, còn những phần khác giữ nguyên.
   >

*(Dự phòng nếu bị hỏi: lịch cũ thiếu slot khách sạn sẽ nhận 409 và nút **Tối ưu lại lịch trình**. Đó là hành vi đúng, không phải lỗi.)*

**[Slide 4]**

> Cuối cùng là phần kiểm thử. Nhóm có suite `uc04-incident` chạy các kịch bản mưa, đóng cửa, trễ giờ, mệt, ngắt kết nối 1 và 2 lần, hai request đồng thời, và model timeout. Yêu cầu là resume đúng 100%, giữ slot đã hoàn thành 100%, và ít nhất 85% phương án qua validator. Trace mẫu đã che dữ liệu nằm trong thư mục `docs/traces`.
>
> Phần UC-04 của mình tới đây là hết, cảm ơn mọi người.
