# UC-04 — Xử lý sự cố, Checkpoint, Compaction và Resume

> Tài liệu ôn nhanh để thuyết trình. Nguồn: `docs/use-cases/UC-04-incident.md`, `apps/backend/src/modules/trip/incident_service.py`, `apps/backend/src/agentic/workflows/trip/incident.py`, `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx`.

---

## 1. Tổng quan chức năng và luồng xử lý

### UC-04 giải quyết chuyện gì?

Đang đi chơi thì trời mưa, quán đóng cửa, bị trễ giờ hay đơn giản là mệt. Người dùng báo sự cố, app đưa ra các phương án sửa lịch phù hợp. Lịch chỉ thay đổi khi người dùng bấm xác nhận. Nếu tắt app giữa chừng, mở lại vẫn thấy đúng các phương án đang chờ.

### Chức năng hiện có

| Chức năng                                                                                                                         | Ở đâu                                                   |
| ----------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| Nút **Báo sự cố** từ Trang chủ và màn Lịch trình                                                                    | Mobile                                                     |
| Chọn loại sự cố: `delay` (trễ giờ), `fatigue` (mệt), `poi_closed` (đóng cửa), `heavy_rain` (mưa lớn), `other` | Mobile, bước 1                                           |
| Chọn ngày và hoạt động bị ảnh hưởng                                                                                       | Mobile, bước 2                                           |
| Sinh phương án, mỗi phương án có `cost_delta_vnd`, `requires_booking_change`, trạng thái thời tiết                  | `POST /api/trips/{id}/incident/report`                   |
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
- **Phương án tất định**: bỏ bớt hoạt động bị ảnh hưởng mà không gọi model. Đây là đường dự phòng khi model lỗi, miễn là phương án vẫn qua kiểm tra hợp lệ.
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
  |<-- các phương án -----------|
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

- **Ý chính cần nói:** UC-04 giúp sửa phần lịch bị ảnh hưởng; người dùng vẫn chọn phương án cuối cùng.
- Bối cảnh: mưa lớn ở Đà Lạt, điểm tham quan đóng cửa, trễ 2 tiếng, mệt
- Mục tiêu: sửa lịch nhanh, không phá phần đã đi và đã đặt chỗ
- Người dùng luôn là người quyết định cuối cùng

*Hình:* ảnh chụp màn chọn loại sự cố (5 ô icon).

*Dẫn chứng khi cần:* `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx:68` (5 loại sự cố), `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx:191` (chỉ cập nhật khi chọn và xác nhận).

### Slide 2 — Luồng xử lý

- **Ý chính cần nói:** báo sự cố → kiểm tra lịch → tạo phương án → chờ xác nhận; lịch chưa đổi ở bước xem phương án.
- Báo sự cố → checkpoint → sinh phương án → chờ người dùng → xác nhận
- Hai nguồn phương án: planner (model) và phương án giảm hoạt động (tất định)
- Validator UC-02 chạy lại trên từng phương án

*Hình:* sơ đồ tuần tự Mobile → FastAPI → LangGraph/DB như ở Section 1.

*Dẫn chứng khi cần:* `apps/backend/src/agentic/workflows/trip/incident.py:28` (lưu trạng thái trước khi tìm phương án), `apps/backend/src/modules/trip/incident_service.py:525` (phương án dự phòng), `apps/backend/src/modules/trip/incident_service.py:760` (thay lịch khi xác nhận).

### Slide 3 — Compaction khi phiên dài

- **Ý chính cần nói:** khi thông tin đầu vào quá dài, hệ thống giữ lại những gì cần thiết để tiếp tục sửa lịch.
- Ngưỡng: 75% `effective_prompt_budget`, chừa ≥2.000 token cho đầu ra
- Tóm tắt 5 mục bắt buộc thay cho lịch sử dài
- Che dữ liệu riêng tư: chỉ ghi số trẻ em, không ghi nội dung ghi chú di chuyển

*Hình:* hai khối prompt trước/sau nén, ghi `tokens_before` và `tokens_after`.

*Dẫn chứng khi cần:* `apps/backend/src/agentic/runtime/context_budget.py:8` (ngưỡng 75%), `apps/backend/src/agentic/runtime/compaction.py:212` (chỉ giữ số trẻ em), `apps/backend/src/agentic/runtime/compaction.py:233` (bỏ ghi chú di chuyển).

### Slide 4 — Tạm dừng rồi tiếp tục

- **Ý chính cần nói:** đang xem phương án mà rời app thì quay lại vẫn thấy quyết định đang chờ, không phải lập lịch lại.
- Phương án được lưu cùng trạng thái chuyến đi; khi vào lại, màn hình đọc quyết định đang chờ và mở bước chọn phương án.
- Lịch chỉ cập nhật sau nút **Xác nhận phương án**.

*Hình:* hai ảnh màn phương án trước và sau khi mở lại app.

*Dẫn chứng khi cần:* `apps/backend/src/agentic/workflows/trip/incident.py:38` (lưu quyết định đang chờ), `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx:119` (khôi phục khi mở màn), `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx:196` (gửi lựa chọn xác nhận).

### Slide 5 — Kiểm thử và kết quả

- **Ý chính cần nói:** nhóm kiểm tra cả lúc luồng bình thường lẫn khi bị gián đoạn hoặc model lỗi.
- Suite `uc04-incident` với các kịch bản: mưa, đóng cửa, trễ, mệt, ngắt kết nối, request đồng thời, model timeout
- Các ngưỡng: resume 100%, giữ slot 100%, validator ≥85%
- Trace đã che dữ liệu: `docs/traces/UC-04-incident.jsonl`

*Hình:* bảng kết quả eval (nếu có kết quả chạy gần đây) + một đoạn trace.

*Dẫn chứng khi cần:* `evals/suites.json:96` (suite và các ngưỡng), `apps/backend/src/modules/trip/incident_service.py:713` (kiểm tra lại trước khi lưu lựa chọn).

---

## 3. Kịch bản thuyết trình và demo

**[Slide 1]**

> Phần của mình là UC-04, tức là xử lý khi chuyến đi có sự cố. Lên lịch xong thì dễ, nhưng đi thực tế thì kiểu gì cũng có chuyện: đang ở Đà Lạt thì mưa to, tới nơi thì quán đóng cửa, hoặc đi cả buổi sáng rồi mệt không muốn đi nữa. UC-04 giúp người dùng sửa lịch ngay lúc đó, mà không làm hỏng mấy phần đã đi hay đã đặt chỗ.
>
> Điều mình muốn nhấn mạnh là app chỉ đề xuất cách sửa. Người đi chơi mới là người quyết định có dùng phương án đó hay không.

**[Slide 2]**

> Đầu tiên, người dùng chọn loại sự cố và hoạt động bị ảnh hưởng. Hệ thống kiểm tra xem phần lịch đó có thể sửa được không, rồi lưu lại trạng thái trước khi tìm phương án. Nhờ vậy, lúc đang xem các gợi ý thì lịch cũ vẫn còn nguyên.
>
> Phương án có thể đến từ hai nguồn. Planner dùng model để tìm cách thay hoặc dời hoạt động trong cùng điểm đến. Ngoài ra, hệ thống còn thử một cách đơn giản hơn: giảm bớt hoạt động bị ảnh hưởng. Cách này không phụ thuộc vào model, nên vẫn hữu ích khi model bị lỗi; phương án nào không hợp lệ thì không được đưa ra 
>
> Mỗi phương án đều được kiểm tra lại bằng bộ kiểm tra lịch trình của UC-02. Phương án không đạt sẽ bị loại và lý do được ghi lại. Sau đó app mới đưa những lựa chọn còn lại cho người dùng xem.

**[Slide 3]**

> Nếu thông tin của chuyến đi quá dài, hệ thống sẽ rút gọn trước khi gửi cho model. Khi phần đầu vào chạm ngưỡng 75% dung lượng cho phép, nó giữ lại 5 ý cần thiết: mục tiêu chuyến đi, những ràng buộc, hoạt động đã xong, tình trạng hiện tại và việc còn cần xử lý. Ví dụ, thông tin về trẻ em chỉ giữ số lượng, không đưa tuổi cụ thể vào phần tóm tắt. Nhờ vậy model vẫn có đủ bối cảnh để đề xuất, mà không phải đọc lại cả lịch sử dài.

**[Slide 4]**

> Còn nếu người dùng chưa muốn chọn ngay thì có thể để đó và quay lại sau. Khi mở lại màn **Báo sự cố**, app đọc các phương án đang chờ và đưa mình về bước chọn phương án, không phải tính lại từ đầu. Đây là phần resume. Chỉ khi bấm **Xác nhận phương án** thì lịch trình mới được cập nhật. Mình sẽ cho mọi người xem ngay trên app.

**[Demo]**

> Giờ mình demo thử nhé.

1. *Mở một chuyến đi Đà Lạt đã có lịch, bấm **Báo sự cố**.*
   > Đây là màn báo sự cố, có 5 loại. Mình chọn **Thời tiết xấu**.
   >
2. *Bấm **Tiếp tục**, chọn ngày và một hoạt động ngoài trời buổi chiều.*
   > Giả sử chiều nay mưa, mình chọn hoạt động ngoài trời bị ảnh hưởng. Mấy slot đã hoàn thành thì không chọn được.
   >
3. *Bấm **Tìm phương án điều chỉnh**, chờ kết quả.*
   > App đang tìm phương án. Ở đây mình có thể so sánh các lựa chọn hiện ra: chênh lệch chi phí nếu có dữ liệu, trạng thái đặt chỗ và thông tin thời tiết. Phần nào chưa xác minh được thì app ghi rõ.
   >
4. *Tắt hẳn app, mở lại, vào lại màn **Báo sự cố**.*
   > Giờ mình đóng app khi chưa chọn. Mở lại màn này, các phương án đang chờ vẫn còn và mình trở về bước chọn. Đây là phần resume.
   >
5. *Chọn một phương án → **Tiếp tục** → **Xác nhận phương án**.*
   > Lịch chỉ đổi khi mình bấm xác nhận. Xong rồi, màn hình báo đã cập nhật lịch trình.
   >
6. *Bấm **Xem lịch trình**.*
   > Quay lại lịch thì thấy phần bị ảnh hưởng đã được điều chỉnh theo phương án mình chọn. Các hoạt động đã hoàn thành và đặt chỗ đã xác nhận vẫn được giữ.
   >

*(Dự phòng nếu bị hỏi: lịch cũ thiếu slot khách sạn sẽ nhận 409 và nút **Tối ưu lại lịch trình**. Đó là hành vi đúng, không phải lỗi.)*

**[Slide 5]**

> Cuối cùng là phần kiểm thử. Nhóm có bộ kịch bản cho những tình huống dễ làm hỏng luồng này: mưa, điểm đóng cửa, trễ giờ, mệt, mở lại sau khi gián đoạn, hai lần xác nhận cùng lúc và model bị timeout. Mục tiêu là khôi phục đúng phương án đang chờ ở mọi ca kiểm thử, không làm thay đổi hoạt động đã hoàn thành, và ít nhất 85% phương án qua bộ kiểm tra lịch trình. Đây là các ngưỡng đánh giá; khi thuyết trình kết quả thực tế, mình sẽ nhìn vào bảng chạy eval trên slide. Nhóm cũng có trace mẫu đã che dữ liệu nhạy cảm để xem hệ thống đã xử lý từng bước ra sao.
>
> Phần UC-04 của mình tới đây là hết, cảm ơn mọi người.
