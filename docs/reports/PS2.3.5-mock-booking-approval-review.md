# Báo Cáo Đánh Giá & Kế Hoạch Hoàn Thiện: PS2.3.5 — Backend: Human Approval Cho Mock Booking

> **Mã công việc**: `PS2.3.5` (GitHub Issue #55)  
> **Người thực hiện**: Backend Team (`nguyenkhaan`)  
> **Thời điểm review**: 13-11-2026  
> **Cập nhật 18/11/2026**: Backend mock booking đã có API theo D-25; tích hợp mobile thuộc PS2.3.6–PS2.3.7. Báo cáo ngày 13/11 bên dưới là lịch sử review, không phải bằng chứng CI hiện tại.

## Đối chiếu và sửa lỗi ngày 18/11/2026

- Hold, booking và kết quả retry hiện lưu bền vững trong `trip_states.state_json`; `approval_records` giữ quyền duyệt một lần. Gateway chỉ cung cấp dữ liệu giá giả lập cho luồng API.
- Đã tái hiện lỗi `HTTPException` thoát khỏi booking tool, khiến registry không ghi trace lỗi. Sau sửa, cả bốn tool chuyển lỗi service thành `ToolError` đã che detail; registry ghi code/source theo contract hiện có. Test hồi quy bao phủ bốn tool và bảy mã HTTP, kèm test trace lỗi không chứa detail.
- CI bổ sung `tests.test_booking_state` cùng `tests.test_booking_tools`, bảo vệ cách tính tổng chi và phục hồi kết quả retry.
- Kiểm tra offline cho booking tools/state/registry/trace: 40 test pass. Không suy ra toàn bộ CI xanh: lượt kiểm tra backend đầy đủ trước đó có 9 failure và 23 error, chưa xác định nguyên nhân từng lỗi trong thay đổi này.
- Chạy lại 13 integration test booking trên schema `integration_test`: 13 pass, không skip. Ruff format/lint, mypy và kiểm tra OpenAPI/generated types đều pass.
- D-25, product spec, contract và tài liệu UI thống nhất rằng API booking đã tồn tại; UI chưa tích hợp vẫn Demo/Ẩn.

## Lịch sử review ngày 13/11/2026

---

## 1. Đánh giá chi tiết 9 tiêu chí của Issue #55

| # | Tiêu chí yêu cầu | Trạng thái | Đánh giá kỹ thuật |
|---|------------------|:----------:|-------------------|
| **1** | Định nghĩa request/response DTO và đăng ký tool `search_availability`, `hold_booking`, `confirm_booking`, `cancel_booking` với schema/quyền tương ứng; không đưa approval token thô vào response không cần thiết. | **ĐẠT** ✅ | - DTO tại `apps/backend/src/modules/booking/booking_dto.py` chuẩn xác. Response không lộ `approval_id`.<br>- Tool contract tại `src/agentic/tools/booking/contract.py` ẩn `approval_id` khỏi model schema.<br>- Đã đồng bộ OpenAPI schema sang mobile client. |
| **2** | Triển khai search/hold với idempotency key và thời hạn hold. | **ĐẠT** ✅ | `MockBookingGateway` lưu `(user_id, trip_id, destination_id, idempotency_key)`, TTL 10 phút (`HOLD_TTL`). Gọi lại với cùng key trả về đúng hold cũ. |
| **3** | Trả response đủ giá, chính sách hủy, tổng chi và ngân sách còn lại để UI xác nhận. | **ĐẠT** ✅ | `HoldBookingResponse` và `SearchAvailabilityResponse` trả đủ: `price_vnd`, `cancellation_policy`, `total_planned_cost_vnd`, `budget_remaining_vnd`, `over_budget`. |
| **4** | Cảnh báo và yêu cầu xác nhận lại nếu giá thay đổi hoặc vượt ngân sách. | **ĐẠT** ✅ | Có cờ `price_changed` (`none`/`increased`/`decreased`) và `over_budget`. Cả `issue_approval` và `confirm_booking` đều kiểm tra giá catalog; nếu giá lệch sẽ quăng HTTP 409 `conflict`. |
| **5** | Chỉ phát `approval_id` sau thao tác xác nhận rõ ràng của đúng người dùng. | **ĐẠT** ✅ | `approval_id` chỉ được sinh ra tại endpoint `POST /api/trips/{trip_id}/booking/approval` với xác thực JWT `CurrentUser`. Search và Hold tuyệt đối không trả token này. |
| **6** | Gắn approval với user, trip, hold, giá, action và thời hạn; chỉ dùng một lần. | **ĐẠT** ✅ | Bảng `approval_records` có ràng buộc khóa ngoại kép tới `trip_states (trip_id, user_id, destination_id)`. Hàm `consume_approval` dùng CAS nguyên tử chuyển trạng thái `pending -> consumed` trong cùng transaction. |
| **7** | Mock confirm/cancel phải từ chối approval sai action, sai giá, sai owner, hết hạn hoặc đã dùng. | **ĐẠT** ✅ | Mọi điều kiện (action, giá, user_id, expiry, status pending) được kiểm tra chặt trong mệnh đề `WHERE` của câu lệnh `UPDATE approval_records`. Vi phạm trả ngay HTTP 409. |
| **8** | Không ghi approval token thô vào trace. | **ĐẠT** ✅ | Hàm `_persist` chỉ ghi trace `event_type=approval_decision` với metadata `{"action": booking.status, "rule": "mock_booking"}`. `approval_id` nằm trong danh sách redaction regex của hệ thống. |
| **9** | Viết test idempotency, replay, cross-user, changed price và missing approval. | **ĐẠT** ✅ | File `test_booking_tools.py` pass 17/17 unit tests; `tests/integration/test_booking_api.py` pass 8/8 integration tests (bao gồm route cancel flow). |

---

## 2. Chi tiết các lỗi cần sửa

### 🔴 Lỗi 1: Test Integration Fail — `test_confirm_requires_approval_and_rejects_wrong_price`
- **File**: `apps/backend/tests/integration/test_booking_api.py` (Dòng 138–166)
- **Triệu chứng**: `AssertionError: HTTPException not raised`
- **Nguyên nhân gốc rễ**: 
  Trong hàm `full_confirm_flow`, biến `approval` được sinh ra với `displayed_price_vnd = hold.price_vnd` (900.000 VNĐ). Khi đoạn test "Changed price" gọi `confirm_booking` với biến `approval` này, giá truyền vào khớp hoàn toàn với giá hold nên lệnh confirm thành công thay vì ném lỗi HTTP 409.
- **Cách khắc phục**:
  Tạo riêng một approval với giá hiển thị sai khác (`hold.price_vnd + 100_000`) để kiểm tra việc từ chối khi giá không khớp:

```python
        # Changed price: approval bound to a different displayed price.
        wrong_price_approval = await self.service_call(
            "issue_approval",
            self.user_a,
            trip.trip_id,
            {
                "action": "confirm",
                "hold_id": hold.hold_id,
                "displayed_price_vnd": hold.price_vnd + 100_000,
                "idempotency_key": "approve-wrong-price",
            },
        )
        await self.assert_http_error(
            409,
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": wrong_price_approval.approval_id,
                "idempotency_key": "changed-price",
            },
        )
```

---

### 🔴 Lỗi 2: Test Integration Fail — `test_cross_user_confirm_is_rejected`
- **File**: `apps/backend/tests/integration/test_booking_api.py` (Dòng 198–212)
- **Triệu chứng**: `AssertionError: 404 != 409`
- **Nguyên nhân gốc rễ**: 
  Test gọi `confirm_booking(self.user_b, trip.trip_id, ...)` trên chuyến đi thuộc về `user_a`.
  Ở tầng `BookingService.confirm_booking`, dòng đầu tiên gọi `trip = await self._trips.get_trip(user_id, trip_id)`. Do `TripService.get_trip` lọc theo `user_id == user_b`, hệ thống ném HTTP 404 ("Trip not found") để bảo vệ sự cô lập người dùng. Tuy nhiên, test lại assert mong đợi mã `409`.
- **Cách khắc phục**:
  - Kiểm tra trường hợp user khác gọi trên trip không sở hữu: mong đợi **HTTP 404** (User Isolation).
  - Kiểm tra trường hợp user khác có trip riêng nhưng cố dùng trộm `approval_id` của `user_a`: mong đợi **HTTP 409** (Approval Invalid / Cross-user).

```python
    async def test_cross_user_confirm_is_rejected(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)

        # 1. User B không thể thao tác trên trip của User A -> 404 Not Found
        await self.assert_http_error(
            404,
            "confirm_booking",
            self.user_b,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "cross-user-trip",
            },
        )

        # 2. User B có trip riêng nhưng dùng trộm approval của User A -> 409 Conflict
        trip_b = await self._create_trip(self.user_b, "da-lat")
        await self.assert_http_error(
            409,
            "confirm_booking",
            self.user_b,
            trip_b.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "cross-user-approval",
            },
        )
```

---

### 🟡 Lỗi 3: Lỗi Format / Sắp xếp Imports
- **File**: `apps/backend/tests/test_booking_tools.py`
- **Triệu chứng**: Ruff báo lỗi `I001 [*] Import block is un-sorted or un-formatted` tại dòng 3.
- **Cách khắc phục**:
  Chạy lệnh tự động sửa:
  ```powershell
  cd apps/backend
  uv run --locked ruff check --fix tests/test_booking_tools.py
  uv run --locked ruff format tests/test_booking_tools.py
  ```

---

### 🟡 Lỗi 4: Lệch hợp đồng API (Contract Drift) với Mobile
- **Triệu chứng**: Chạy `bun run api:check-generated` trong `apps/mobile` bị báo lỗi drift:
  ```text
  Generated API contract drift: openapi.json, src/api/generated/schema.ts
  ```
- **Nguyên nhân**: Đã gắn `booking_router` vào `app.py` nhưng chưa export lại `openapi.json` và generate lại `schema.ts` cho mobile.
- **Cách khắc phục**:
  ```powershell
  cd apps/mobile
  bun run api:generate
  bun run api:check-generated
  ```

---

### 🟡 Lỗi 5: Thiếu khai báo test trong Pipeline CI
- **File**: `scripts/run-ci.sh`
- **Triệu chứng**: `tests.test_booking_tools` chưa có trong danh sách chạy unit test offline của CI.
- **Cách khắc phục**:
  Mở `scripts/run-ci.sh` và bổ sung `tests.test_booking_tools` vào dòng chạy `uv run --locked python -m unittest ...`.

---

## 3. Danh sách các việc cần làm (Action Plan)

- [x] **Bước 1**: Sửa mã nguồn file `apps/backend/tests/integration/test_booking_api.py` (khắc phục 2 lỗi test fail ở mục 2).
- [x] **Bước 2**: Chạy lại unit test & integration test của booking:
  ```powershell
  cd apps/backend
  uv run --locked python -m unittest tests.test_booking_tools tests.integration.test_booking_api
  ```
- [x] **Bước 3**: Format và kiểm tra linting:
  ```powershell
  cd apps/backend
  uv run --locked ruff check --fix .
  uv run --locked ruff format .
  uv run --locked mypy --explicit-package-bases src
  ```
- [x] **Bước 4**: Đồng bộ OpenAPI sang mobile client:
  ```powershell
  cd apps/mobile
  bun run api:generate
  bun run api:check-generated
  ```
- [x] **Bước 5**: Thêm `tests.test_booking_tools` vào `scripts/run-ci.sh`.
- [x] **Bước 6**: Chạy kiểm tra CI toàn diện:
  ```powershell
  ./scripts/run-ci.sh
  ```
- [x] **Bước 7**: Cập nhật trạng thái checklist trong tài liệu kế hoạch:
  - File: `docs/plans/P2.MoRongNangLuc/03-state-workflow-va-uc04.md` mục `## PS2.3.5`.
  - Tích các ô `[x]` tương ứng khi toàn bộ test đã pass.
