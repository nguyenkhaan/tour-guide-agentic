# Thiết kế lại hỏi đáp tạo lịch trình trong Cuộc trò chuyện mới

- **Ngày:** 07/12/2026
- **Trạng thái:** Chờ người dùng duyệt; đổi phạm vi D-26/UC-07 cần nhóm xác nhận (AGENTS.md §3)
- **Review:** đã qua một vòng review độc lập ngày 07/12/2026 (mục 11)
- **Phạm vi:** `PlanChatGraph` (`apps/backend/src/agentic/workflows/plan_chat/`), `NarrationService._plan_turn`, phần gợi ý lưu sở thích trong `NarrationChatScreen`
- **Liên quan:** D-26 (cập nhật 02/12 và 05/12), D-27, ADR `20261205-bg-multi-agent-chat-planning`, UC-01, UC-07

## 1. Mục đích và lý do

Trong **Cuộc trò chuyện mới** (`intent="auto"`), người dùng tạo lịch trình bằng cách trò chuyện. Hiện tại luồng này hay mất ngữ cảnh. Ví dụ, người dùng gõ "Tôi muốn một chuyến đi 2 người", agent hỏi lại, người dùng trả lời "Đà Lạt", và câu trả lời đó bị chuyển sang hỏi đáp RAG thay vì được hiểu là điểm đến.

Nguyên nhân đã xác định trong code:

1. **Model không nhìn thấy hội thoại.** `extract_plans` chỉ gửi `previous_user_requirements` (JSON đã trích xuất) và câu hiện tại. Model không biết agent vừa hỏi gì, nên câu trả lời ngắn ("Đà Lạt", "2 triệu") dễ bị xếp vào `knowledge`. Khi đó `_plan_turn` trả `None` và câu rơi sang RAG.
2. **Câu trả lời về sở thích không tới được planner.** Khi `prepare_memory_input` coi câu là sở thích thuần (`only_preferences`), `_public_question` trả `None`. `narrate` chỉ gọi `_plan_turn` khi `question is not None` (`narration_service.py:446`), nên câu này rơi vào nhánh `memory_only` (`:465-501`). Nhánh đó chỉ lưu tin nhắn của người dùng, không có câu trả lời. Tin nhắn người dùng cuối cùng đó còn làm hỏng kiểm tra "đề xuất liền kề". Cùng lúc đó hộp thoại `MemorySuggestionDialog` bật lên giữa chừng.
3. **Hỏi dồn.** `build_trip_profile` sinh tối đa 3 câu, thêm câu về chỗ ở, rồi ghép vào một tin nhắn.
4. **Prompt quá tải.** Prompt khoảng 100 dòng, phần lớn để xử lý 1–3 kế hoạch song song (`plan_index`, merge theo từng kế hoạch, delta POI theo từng kế hoạch).
5. **Bản nháp hết hạn sau 30 phút không hoạt động.** Sau đó cuộc trò chuyện coi như bắt đầu lại.

Mục tiêu: agent hỏi **đúng một câu mỗi lượt**, nhớ những gì đã biết, phân biệt chắc chắn giữa hỏi đáp RAG và hỏi đáp tạo lịch trình, và đưa ra một đề xuất khi đủ thông tin.

## 2. Ba chức năng trò chuyện của ứng dụng

| Chức năng | Màn hình / lối vào | Ai quyết định luồng | Thay đổi lần này |
| --- | --- | --- | --- |
| Hỏi đáp về lịch trình đang mở | Trợ lý hành trình (nút **Hỏi AI** trên lịch trình, D-27) | Lối vào (session `trip_companion`) | Không |
| Hỏi đáp RAG về địa điểm | Cuộc trò chuyện mới, Guide/POI (`intent="knowledge"`) | Lối vào, hoặc bộ phân luồng trong Cuộc trò chuyện mới | Chỉ đổi thời điểm gửi gợi ý lưu sở thích (mục 6.4) |
| Hỏi đáp để tạo lịch trình | Cuộc trò chuyện mới (`intent="auto"`) | Bộ phân luồng theo trạng thái phiên (mục 5) | **Viết lại** |

Cuộc trò chuyện mới không đọc dữ liệu của chuyến đã lưu. Khi người dùng hỏi về một chuyến đã lưu, agent trả một câu cố định hướng dẫn mở chuyến đó trong tab Kế hoạch và bấm **Hỏi AI**.

## 3. Mục tiêu, không làm, phản mục tiêu

**Mục tiêu**
- Mỗi lượt hỏi đúng một câu, cho trường còn thiếu tiếp theo theo thứ tự cố định.
- Không hỏi lại trường đã biết, dù trường đó có từ câu trước, từ câu nói gộp nhiều thông tin, hay từ hồ sơ đã lưu.
- Khi đang có bản nháp dở, câu trả lời ngắn luôn được hiểu là câu trả lời cho câu hỏi đang chờ.
- Người dùng có thể hỏi kiến thức (RAG) giữa chừng. Agent trả lời xong thì nhắc lại câu hỏi đang dở, và bản nháp không mất.
- Sở thích nói trong chat được dùng ngay cho kế hoạch. Gợi ý lưu sở thích chỉ hiện một lần, ngay trong chat, ở lượt đề xuất.
- Mỗi lần đề xuất **đúng một** kế hoạch.

**Không làm**
- Không đổi job nền, giới hạn job, thẻ kế hoạch, `TripPlanningService` hay UC-06.
- Không đổi Trợ lý hành trình, `NarrationGraph` hay pipeline RAG.
- Không để model tự viết câu hỏi (cách C để sau).
- Không thêm bảng DB hay migration.

**Phản mục tiêu** (code chạy được nhưng vẫn coi là hỏng)
- Một lượt hỏi từ hai câu trở lên.
- Câu trả lời cho câu hỏi đang chờ bị chuyển sang RAG.
- Agent tự đoán ngày, số người, ngân sách hoặc chỗ ở.
- Hộp thoại sở thích bật lên giữa chuỗi câu hỏi lập kế hoạch.

## 4. Các cách đã cân nhắc

| Cách | Mô tả | Được | Mất |
| --- | --- | --- | --- |
| **A. Code quyết định hỏi gì, model chỉ đọc (đã chọn)** | Phiên lưu bản nháp và trường đang chờ. Model phân loại lượt và trích các trường. Code gộp, kiểm tra, chọn trường thiếu tiếp theo và hỏi bằng câu mẫu. | Chắc chắn hỏi một câu, dễ test và eval, prompt ngắn, đúng nguyên tắc "kiểm tra bắt buộc nằm ở code" trong AGENTS.md | Câu hỏi theo mẫu, hơi "máy" |
| B. Model tự dẫn dắt (agent dùng tool) | Model tự viết câu hỏi, gọi `update_draft` / `propose_plan` | Tự nhiên nhất | Model quyết định hỏi gì nên dễ lặp lại lỗi hiện tại; khó chấm eval; trái AGENTS.md |
| C. A cộng model diễn đạt câu hỏi | Như A, thêm một lần gọi model để viết câu hỏi | Tự nhiên hơn mà vẫn kiểm soát được | Chậm hơn, tốn hơn, phải kiểm tra để câu model viết không tự bịa |

Người dùng chọn **A** ngày 07/12/2026. Sau này có thể nâng lên C mà không đổi kiến trúc.

## 5. Phân luồng trong Cuộc trò chuyện mới

Bộ phân luồng là code thường, chạy trước mọi lần gọi model. Đầu vào là trạng thái bản nháp mới nhất của phiên (mục 6.1):

| Trạng thái phiên | Cách xử lý câu mới |
| --- | --- |
| Không có bản nháp đang hoạt động | Model phân loại `plan` / `knowledge` / `saved_trip`. Nếu `plan`: tạo bản nháp, trích trường, hỏi trường thiếu tiếp theo. Nếu `knowledge`: đi luồng RAG như hiện tại. Nếu `saved_trip`: trả câu hướng dẫn cố định. |
| Có bản nháp, đang chờ một trường | Mặc định là `answer`. Model chỉ được trả `knowledge` khi câu rõ ràng là hỏi kiến thức địa điểm và không chứa câu trả lời cho trường đang chờ. Người dùng cũng có thể `cancel` ("thôi không lập nữa"). |
| Có đề xuất đang chờ xác nhận | `approve` / `cancel` / `answer` (sửa bản nháp rồi đề xuất lại) / `knowledge`. Xác nhận bằng lời giữ nguyên quy tắc liền kề hiện tại (ADR 20261205). |

Khi lượt bị xếp `knowledge` trong lúc bản nháp còn dở, câu trả lời RAG giữ nguyên nội dung và nguồn. Server **nối thêm một dòng cố định** ở cuối: "Quay lại kế hoạch: <câu hỏi đang chờ>". Dòng này đến từ câu mẫu chứ không do model sinh, nên không cần kiểm tra trích dẫn. Bản nháp không bị thay đổi. Về cơ chế: `_plan_turn` trả về tín hiệu "chuyển sang RAG" kèm câu hỏi đang chờ, thay vì `None` trơn. `narrate` chạy luồng RAG như cũ, rồi nối dòng nhắc vào `answer` trước khi lưu tin nhắn, **chỉ khi RAG trả một câu trả lời được lưu** (`completed` hoặc `insufficient_evidence`). Khi RAG lỗi (`provider_unavailable`, `generation_failed`, `answer=None`), luồng lỗi giữ nguyên như hiện tại: không lưu tin nhắn, mobile báo lỗi. Bản nháp vẫn còn, nên lượt sau agent vẫn đang chờ đúng trường cũ.

Một lượt `plan` khi chưa có bản nháp nhưng đã có bản nháp cũ hết hạn hoặc đã xác nhận thì sẽ tạo bản nháp mới. Người dùng nói rõ muốn lập chuyến mới ("lập chuyến khác đi Nha Trang") trong khi bản nháp còn dở cũng tạo bản nháp mới. Bản nháp cũ bị thay thế, và đề xuất của nó (nếu có) chuyển sang `superseded` như hiện tại.

## 6. Thiết kế chi tiết

### 6.1 Trạng thái phiên

Thay `ChatPlanState` / `PlanChatExtraction` bằng một trạng thái cho một chuyến đi. Trạng thái vẫn lưu trong `messages.metadata_json["plan_chat_state"]` của tin nhắn assistant, nên không cần migration:

```python
class PlanDraft(TripProfileExtractionFields):
    preferred_poi_ids: list[str] = []      # tối đa 20, chỉ ID trong catalog của destination
    notes: str | None = None               # chỉ ghi chú đã qua sanitize_replan_instruction, như hiện tại
    preferences_asked: bool = False        # đã hỏi câu tùy chọn về sở thích chưa

class PlanIntakeState(BaseModel):
    version: Literal[2] = 2
    draft: PlanDraft
    awaiting_field: Literal["destination", "dates", "travelers", "child_height_cm",
                            "budget", "lodging", "preferences"] | None
    proposal: PlanProposalDTO | None = None
    preference_message_ids: tuple[UUID, ...] = ()  # tin nhắn user trong bản nháp có sở thích (mục 6.4)
    draft_expires_at: datetime                       # 24 giờ kể từ lượt lập kế hoạch cuối
    proposal_expires_at: datetime | None = None      # 30 phút kể từ khi đưa ra đề xuất, như hiện tại
```

- **Hai thời hạn tách nhau.** Bản nháp sống **24 giờ** kể từ lượt lập kế hoạch cuối, thay cho 30 phút. *(Quyết định của tôi: 30 phút quá ngắn khi người dùng hỏi kiến thức xen giữa.)* Đề xuất vẫn chỉ xác nhận được trong **30 phút** và chỉ dùng được một lần, như hiện tại. Nếu đề xuất hết hạn mà bản nháp còn, lượt tiếp theo (kể cả "chốt nhé") sẽ kiểm tra lại bản nháp với `today` mới rồi đề xuất lại. Nếu ngày đi đã qua thì hỏi lại ngày.
- `PlanDraft` chỉ lưu các giá trị đã chuẩn hóa (interests, pace, transport, notes đã sanitize), giống `ChatPlanState` hiện nay. Câu gốc của người dùng không được chép vào trạng thái.
- Các trường `plan_count`, `plan_index`, `title`, `variation_focus`, `added/removed_poi_ids` theo từng kế hoạch, `preferred_poi_limit_plan_index` đều bị bỏ.
- **Trạng thái cũ.** Dòng mang `ChatPlanState` cũ (có khóa `intake`, không có `version`) được coi là hết hạn. `_latest_plan_state` coi như không có bản nháp. Lịch sử (`conversation_service.py:860-870`) vẫn đọc được đề xuất cũ và hiển thị `expired` thay vì làm mất thẻ, nhờ một bộ đọc tối thiểu cho dạng cũ chỉ lấy `expires_at`.

### 6.2 Một lượt gọi model: phân loại và trích trường

Mỗi lượt có **đúng một** lần gọi `invoke_structured_model`, với schema:

```python
class PlanTurn(BaseModel):
    kind: Literal["plan", "answer", "knowledge", "saved_trip", "approve", "cancel"]
    patch: PlanPatch          # các trường nói trong câu này; null/rỗng nếu không nói
    add_poi_ids: list[str]    # điểm muốn thêm
    remove_poi_ids: list[str] # điểm muốn bỏ hoặc tránh
    start_new_plan: bool      # người dùng nói rõ muốn lập chuyến khác
```

Dữ liệu gửi cho model (đều là dữ liệu không tin cậy, không phải chỉ dẫn):
- `today`, `destination_catalog`, `poi_catalog` (chỉ của destination trong bản nháp; nếu chưa có destination thì gửi cả hai);
- `draft` hiện tại, `awaiting_field`, `pending_question` (câu mẫu vừa hỏi), `has_pending_proposal`;
- `recent_turns`: **6 tin nhắn gần nhất** (cả user và assistant) của đúng phiên và owner, theo thứ tự thời gian, mỗi tin cắt còn 300 ký tự, bỏ tin `background_plan_delivery`. Nội dung lấy từ bảng `messages`, vốn đã được redact khi lưu;
- `message`: câu hiện tại.

Các `kind` được phép phụ thuộc trạng thái (mục 5). Code ép về giá trị hợp lệ: ví dụ không có đề xuất thì `approve` và `cancel` thành `answer` hoặc `plan`, không có bản nháp thì `answer` thành `plan`.

Prompt mới giữ các quy tắc an toàn đang có: không đoán ngày, số người, ngân sách hay chỗ ở; thời lượng không phải là ngày; chép nguyên văn tên điểm đến vào `requested_destination`; đọc DD/MM/YYYY và "triệu"; quy tắc `lodging` none/auto/selected; không chép tên, thông tin riêng tư hay sức khỏe. Prompt bỏ toàn bộ phần dành cho nhiều kế hoạch. Mục tiêu dưới 40 dòng.

### 6.3 Gộp, kiểm tra và chọn câu hỏi tiếp theo (code thường)

1. **Gộp:** trường nào có trong `patch` thì ghi đè bản nháp. `preferred_poi_ids = (cũ + add) − remove`, chỉ giữ ID thuộc catalog của destination hiện tại. Đổi destination thì xóa POI và chỗ ở cụ thể đã chọn. Giữ logic hiện có: đổi một đầu ngày thì kiểm tra lại `stated_duration_days`, đổi số trẻ mà không nói số người lớn thì giữ số người lớn cũ.
2. **Điền từ hồ sơ:** chỉ cho các trường bản nháp còn thiếu, dùng `GetUserPreferencesTool` như `resolve_plan` hiện tại (travelers, budget, pace, transport, interests). Ghi lại `defaulted_fields` / `overridden_fields`.
3. **Kiểm tra:** gọi `build_trip_profile` (giữ nguyên `validate_profile.py`). Nếu `route="unsupported"`, trả danh sách điểm đến được hỗ trợ và giữ bản nháp, xóa destination để lượt sau hỏi lại.
4. **Chọn trường tiếp theo** theo thứ tự cố định, lấy **trường đầu tiên còn thiếu hoặc không hợp lệ**:
   `destination → dates → travelers → child_height_cm (nếu có trẻ cần) → budget → lodging (nếu đi qua đêm) → preferences (tùy chọn, hỏi đúng một lần)`.
   `preferences` bị bỏ qua nếu bản nháp đã có `interests` hoặc `pace`, hoặc đã hỏi rồi. Sau khi hỏi, câu trả lời nào ("tùy bạn", "không") cũng đặt `preferences_asked=True`.
5. **Câu hỏi:** câu mẫu Việt/Anh cho từng trường, có tiền tố tóm tắt những gì đã biết, ví dụ: "Chuyến Đà Lạt · 2 người lớn. Bạn định đi từ ngày nào đến ngày nào?". Nếu đã có thời lượng mà chưa có ngày đi thì hỏi "…3 ngày, bạn bắt đầu từ ngày nào?". Nếu trường đã được trả lời mà không hợp lệ (quá 5 ngày, ngày về trước ngày đi, quá 6 khách…) thì câu hỏi kèm lý do ngắn. Câu mẫu nằm trong một bảng duy nhất (thay `CLARIFICATION_QUESTIONS` cho chat; wizard UC-01 vẫn dùng bảng cũ).
6. **Đủ thông tin** thì tạo `PlanProposalDTO` với `plan_count=1` và `plans=(spec,)`, giữ nguyên DTO để job nền và mobile không đổi. Câu trả lời dùng `_proposal_summary`, bỏ phần nhiều kế hoạch. Phản hồi là `status="completed"` kèm `plan_proposal`, các lượt hỏi là `status="needs_clarification"`, `persisted=True`.

### 6.4 Sở thích và gợi ý lưu sở thích (UC-07)

**Ràng buộc có sẵn quyết định cách làm.** Memory proposal chỉ nằm trong RAM. Mỗi proposal gắn với `jti` của access JWT, mà JWT chỉ sống 15 phút và đổi `jti` mỗi lần làm mới (`auth_service.py:34,101`). `confirmation_expires_at` cũng không vượt quá 15 phút và hạn của JWT (`memory_proposal_service.py:783-795`). Vì vậy **không thể tạo proposal ở lượt người dùng nói rồi để dành tới lượt đề xuất**: phần lớn sẽ hết hạn trước. Cách làm là ghi nhớ *tin nhắn nào* có sở thích, rồi **tạo proposal mới ngay ở lượt đề xuất**.

- **Đầu vào cho planner.** Trong phiên general chat chưa gắn trip, câu chỉ chứa sở thích (`question is None` nhưng `prepared.safe_text` khác rỗng) **vẫn đi vào `_plan_turn`** với `safe_text`. Điều kiện ở `narration_service.py:446` được nới cho trường hợp này. Chỉ khi `_plan_turn` xếp lượt là `knowledge` thì mới đi tiếp vào nhánh `memory_only` như cũ. Trong đường chạy run, `body.question` đã là `safe_text` (`:292-294`). Phần sức khỏe đã bị redact nên không tới provider.
- **Dùng ngay.** Các sở thích model trích được (interests, pace, transport, notes đã sanitize) đi vào bản nháp và vào đề xuất của kế hoạch này.
- **Phiên general chat chưa gắn trip: `start_run` không tạo suggestion lúc bắt đầu nữa.** `start_run` chuyển `prepared` (đã có sẵn, chỉ tồn tại trong RAM) vào run. Khi chạy xong, `narrate` cho biết lượt đó thuộc luồng nào qua một tín hiệu nội bộ mới (không thêm trường vào DTO công khai), rồi xử lý gợi ý ngay trong run task, trước khi đặt `record.response`. Nhờ đó không còn race giữa `start_run` và run nền:
  - **Lượt lập kế hoạch, sở thích thường** (`prepared.candidates` không có mục nhạy cảm): chưa tạo proposal. `_plan_turn` thêm `message_id` của tin nhắn user vừa lưu vào `PlanIntakeState.preference_message_ids` trong cùng transaction lưu trạng thái. Không ghi lại dòng đó lần thứ hai.
  - **Lượt lập kế hoạch có nội dung sức khỏe hoặc nhạy cảm** (`needs_clarification`, mục `sensitive`, `unsupported_destination`): gọi `suggest_for_input` ngay ở lượt đó và trả `memory_suggestion` như hiện tại. Mobile mở hộp thoại hiện có. Đây là **ngoại lệ duy nhất** mà hộp thoại còn hiện giữa chuỗi câu hỏi. Lý do: nội dung sức khỏe bị redact khỏi tin nhắn đã lưu nên không thể hỏi lại ở cuối, và UC-07 bắt buộc phản hồi `needs_clarification` hoặc xin đồng ý (`UC-07-memory.md:35-37`). Planner vẫn không dùng thông tin sức khỏe, giống hiện tại.
  - **Lượt `knowledge` hoặc RAG**: gọi `suggest_for_input` như hiện tại và gắn vào phản hồi, nên mobile hiện hộp thoại như cũ. *(Quyết định của tôi: hộp thoại RAG giờ hiện khi run xong, không phải ngay lúc bắt đầu. Hành vi lưu không đổi.)*
  - Lối vào `intent="knowledge"`, phiên có `trip_id` và Trợ lý hành trình vẫn tạo suggestion ở `start_run` như cũ.
- **Ở lượt đề xuất.** Server đọc các tin nhắn trong `preference_message_ids` (lọc theo `agent_session_id` và `user_id`), chạy lại `prepare_memory_input` trên nội dung đã lưu (vốn đã redact), gộp candidates bằng `combine_memory_inputs`, rồi gọi `suggest_for_input` với user và `jti` **hiện tại**. Proposal mới có đủ 15 phút. `record.proposer_jti` được đặt theo user của run này, để `_run_view` không lọc mất gợi ý. Mục nào vô hiệu (ví dụ trùng nhau) thì `prepare_memory_input` tự bỏ. Đề xuất mới thay thế đề xuất cũ thì làm lại từ đầu, không cần trạng thái riêng.
- **Mobile.** Với `chatIntent === "auto"`:
  - Bỏ việc gọi `offer()` trong lúc polling khi run còn `running`. Chỉ xử lý `memory_suggestion` khi run đã xong.
  - Nếu run xong có `plan_proposal` và `memory_suggestion.status === "proposed"`: **không mở `MemorySuggestionDialog`**. Gợi ý được lưu vào state riêng của màn hình, khóa theo `proposal_id`, vì lượt đề xuất được lưu vào lịch sử và `finish()` sẽ xóa `lastTurn`. `renderProposal` vẽ một dòng nhỏ dưới tóm tắt: "Lưu '<tóm tắt các mục>' cho các chuyến sau?" kèm hai nút compact **Lưu** và **Không** (`AppButton size="compact"`, theme hiện có).
  - **Lưu** gọi `confirmMemoryProposal` cho từng proposal thường. Proposal **nhạy cảm** hoặc **có `conflicting_memory_ids`** cần đồng ý hoặc chọn mục thay thế (nếu không, confirm trả 409), nên với các proposal này nút **Lưu** mở `ProposalDialog` hiện có. **Không** gọi `declineMemoryProposal`. Xử lý xong, dòng đổi thành một câu xác nhận ngắn.
  - Không bấm gì thì proposal hết hạn trong RAM. Nút Đồng ý/Huỷ kế hoạch không phụ thuộc dòng này. Mở lại lịch sử thì dòng không hiện.
  - Các trường hợp còn lại (`needs_clarification`, lượt RAG, lượt có nội dung sức khỏe) dùng hộp thoại như hiện tại.
- **`POST /api/narration` (đồng bộ)** dùng chung `narrate`, nên phần lập kế hoạch giống hệt. Endpoint này hiện không trả memory suggestion và vẫn giữ như vậy. *(Quyết định của tôi.)*

### 6.5 Các phần được gỡ hoặc giữ

**Gỡ:** logic nhiều kế hoạch trong `plan_chat/contract.py`, `nodes.py`, `graph.py` (`plan_count > 3`, `plan_index`, merge theo từng kế hoạch, `variation_focus`, thông báo "tối đa 3 kế hoạch", tiền tố "Kế hoạch N:"); `PendingProposalStatus` chỉ còn dùng nội bộ để kiểm tra liền kề.

**Sửa theo:** `conversation_service.py` (đọc `plan_chat_state` để đánh dấu đề xuất hết hạn trong lịch sử, `:19`, `:860-870`) phải đọc được cả dạng mới (`proposal_expires_at`) lẫn dạng cũ (mục 6.1). `_latest_message` và kiểm tra liền kề giữ nguyên. Vì câu chỉ có sở thích giờ luôn có câu trả lời trong luồng lập kế hoạch, tin nhắn user không có trả lời sẽ không còn chen vào sau đề xuất nữa.

**Giữ nguyên:** `finish_action`, `CHAT_PLAN_JOBS`, kiểm tra liền kề và `PLAN_APPROVAL_INTERRUPTED`, khóa phiên `FOR UPDATE`, kiểm tra `409 The plan proposal changed`, `build_trip_profile`, `proposal_profile`, DTO của proposal, job và card, mobile card và dock.

**Graph:** `run_plan_chat` vẫn là một LangGraph nhỏ gồm `classify_extract → merge_validate → next_step` để trace theo node như hiện tại. Bước gộp và chọn câu hỏi là code thường.

## 7. Ràng buộc

- `user_id` chỉ lấy từ JWT `sub`. `recent_turns` lọc theo `agent_session_id` và `user_id`. Trace có `destination_id` khi đã biết.
- Không đoán dữ liệu, giữ `null` cho tới khi người dùng nói. Câu hỏi luôn đến từ bảng câu mẫu, không phải từ model.
- Không thêm dependency hay migration. Đổi DTO (nếu có) thì chạy `bun run api:generate` và `bun run api:check-generated`. Dự kiến không đổi DTO công khai, vì `memory_suggestion` đã có sẵn trên `NarrationRunResponse`.
- Thay đổi phạm vi D-26 (từ 1–3 kế hoạch về 1 kế hoạch, phân luồng theo trạng thái, hoãn gợi ý lưu sở thích) **cần nhóm xác nhận** (AGENTS.md §3). Người dùng chọn cách A chưa phải là nhóm duyệt. Khi được xác nhận, ghi thành cập nhật trong `docs/product/decisions.md` trước, rồi cập nhật UC-07 (dòng 35–37: lượt lập kế hoạch trong general chat hoãn gợi ý sở thích thường tới lượt đề xuất, nội dung sức khỏe vẫn hỏi ngay), ADR `20261205` và `apps/*/AGENTS.md` nếu có nhắc tới.

## 8. Kiểm thử và eval

**Backend:** viết lại các test `test_chat_plan_*` liên quan đến nhiều kế hoạch hoặc prompt cũ (`llm_first`, `routing_152`, `dates_150`, `boundaries`). Giữ và chạy lại `approval_guard`, `background_jobs`, `review_outcome_151`. Model được giả lập bằng structured output cố định. Các ca bắt buộc:
1. "Tôi muốn một chuyến đi 2 người" → hỏi đúng một câu về điểm đến. Lượt "Đà Lạt" → `answer`, bản nháp có destination, hỏi ngày. Không lượt nào rơi sang RAG.
2. Một câu đủ mọi trường → đề xuất ngay. Câu thiếu nhiều trường → mỗi lượt hỏi đúng một trường theo thứ tự.
3. Đang chờ `dates`, người dùng hỏi "Hồ Xuân Hương có gì hay?" → RAG trả lời kèm dòng "Quay lại kế hoạch: …", bản nháp không đổi. Lượt sau trả lời ngày vẫn tiếp tục được.
4. Model trả `knowledge` cho một câu chứa câu trả lời hợp lệ của trường đang chờ (ví dụ "15/12 đến 17/12") → code ép thành `answer`, vì patch có trường đang chờ.
5. Sửa sau đề xuất ("đổi thành 3 người") → đề xuất mới, đề xuất cũ `superseded`.
6. Sở thích chỉ nói trong chat (câu `only_preferences`) → vào `_plan_turn` chứ không vào `memory_only`; không có `memory_suggestion` ở lượt hỏi; `preference_message_ids` có tin đó. Ở lượt đề xuất, `memory_suggestion` có proposal **mới tạo** với `jti` hiện tại, kể cả khi lượt nói sở thích đã cách hơn 15 phút hoặc JWT đã làm mới.
6b. Câu có nội dung sức khỏe trong lúc lập kế hoạch → `memory_suggestion` (`needs_clarification` hoặc proposal nhạy cảm) trả ngay ở lượt đó; nội dung sức khỏe không có trong prompt, trạng thái hay trace.
6c. RAG lỗi khi đang có bản nháp → không lưu tin nhắn, không nối dòng nhắc, bản nháp và `awaiting_field` giữ nguyên.
6d. Đề xuất quá 30 phút, bản nháp còn → "chốt nhé" dẫn tới đề xuất lại chứ không tạo job. Dòng trạng thái cũ (`ChatPlanState`) → không có bản nháp, lịch sử hiện đề xuất `expired`.
7. Cô lập owner, phiên và destination cho `recent_turns` và trạng thái.
8. Hồ sơ đã lưu có travelers và budget → không hỏi lại hai trường đó, và chúng nằm trong `defaulted_fields`.

**Mobile:** cập nhật `ChatPlanClarification153`, `NarrationChatPlanning`, `ChatPlanLocalization155`; bỏ các ca nhiều kế hoạch. Thêm test dòng lưu sở thích: Lưu, Không, proposal nhạy cảm hoặc có xung đột mở dialog, không có dialog ở lượt hỏi, không `offer()` khi run còn chạy, dòng vẫn hiện sau khi lịch sử tải lại trong cùng màn hình.

**Eval:** chưa có suite cho plan chat. Thêm fixture hội thoại nhiều lượt vào `evals/fixtures/` và đăng ký suite trong `evals/suites.json`. Các chỉ số: tỉ lệ lượt hỏi đúng một câu, tỉ lệ câu trả lời không bị chuyển sang RAG, tỉ lệ đề xuất có trường khớp gold. Ngưỡng do nhóm quyết định trước khi đăng ký (theo AGENTS.md, ngưỡng eval cần nhóm duyệt).

## 9. Các quyết định của tôi (cần người dùng kiểm tra)

1. Bản nháp sống 24 giờ. Đề xuất vẫn chỉ xác nhận được trong 30 phút, như hiện tại.
2. Mỗi lượt gửi cho model 6 tin gần nhất, mỗi tin tối đa 300 ký tự.
3. Câu hỏi về chuyến đã lưu trong Cuộc trò chuyện mới → câu hướng dẫn cố định, không đọc dữ liệu chuyến.
4. Hộp thoại sở thích của luồng RAG hiện khi run kết thúc thay vì lúc bắt đầu.
5. Proposal nhạy cảm hoặc có xung đột ở dòng lưu sở thích dùng dialog hiện có khi bấm **Lưu**.
7. Câu có nội dung sức khỏe trong lúc lập kế hoạch vẫn bật hộp thoại ngay (ngoại lệ duy nhất, do quyền riêng tư và UC-07).
8. Dòng trạng thái dạng cũ được coi là hết hạn, không chuyển đổi.
9. `POST /api/narration` đồng bộ không trả memory suggestion, như hiện tại.
6. Giữ nguyên `PlanProposalDTO` (`plan_count=1`) để không đổi contract mobile và job nền.

## 10. Để lại cho người triển khai

- Lời văn cụ thể của câu mẫu và tiền tố tóm tắt.
- Tên chính xác của module và hàm mới trong `plan_chat/`.
- Cách tách hoặc gộp các test cũ.
- Cấu trúc fixture eval, trong khuôn khổ `docs/quality/eval-harness-guide.md`.

## 11. Kết quả review độc lập (07/12/2026)

Một agent khác đọc bản thiết kế và đối chiếu với code. Các phát hiện đã được sửa trong bản này:

| Phát hiện | Cách xử lý |
| --- | --- |
| Memory proposal gắn `jti` và sống 15 phút, nên để dành ID tới lượt đề xuất sẽ mất phần lớn | Lưu `preference_message_ids`, tạo proposal mới ở lượt đề xuất (6.4) |
| Thời hạn 24 giờ áp cả cho việc xác nhận đề xuất | Tách `draft_expires_at` (24 giờ) và `proposal_expires_at` (30 phút) (6.1) |
| Nội dung sức khỏe trong lúc lập kế hoạch bị bỏ qua hoàn toàn, trái UC-07 | Vẫn gợi ý ngay ở lượt đó (6.4) |
| Câu chỉ có sở thích không tới được `_plan_turn` (điều kiện `:446`, nhánh `memory_only`) | Sửa mô tả nguyên nhân (mục 1) và cơ chế (6.4) |
| Race giữa `start_run` và run nền khi gắn proposal vào trạng thái | Xử lý gợi ý trong run task, ghi ID trong cùng transaction (6.4) |
| `_run_view` lọc gợi ý theo `proposer_jti` và bỏ cả gói nếu một mục hết hạn | Proposal mới tạo cùng lúc, `proposer_jti` đặt theo run (6.4) |
| Proposal có xung đột trả 409 khi confirm nhanh | Mở dialog hiện có (6.4) |
| Mobile không có chỗ giữ dòng gợi ý sau khi tải lịch sử | State riêng khóa theo `proposal_id`, tắt `offer()` khi đang polling (6.4) |
| Bỏ sót `conversation_service` khi đổi `ChatPlanState`; trạng thái cũ | Thêm vào 6.5, quy tắc đọc dạng cũ (6.1) |
| Dòng nhắc không hiện khi RAG lỗi | Chỉ nối dòng nhắc khi có câu trả lời được lưu (5) |
| `PlanDraft` thiếu `notes`, mâu thuẫn về nội dung lưu | Thêm `notes`, nói rõ chỉ lưu giá trị đã chuẩn hóa (6.1) |
| Đổi phạm vi D-26/UC-07 cần nhóm duyệt | Ghi trong trạng thái và mục 7 |
