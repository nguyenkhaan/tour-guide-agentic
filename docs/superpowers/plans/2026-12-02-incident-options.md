# Incident alternatives Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cho phép khách so sánh tối đa ba phương án xử lý sự cố hợp lệ và xác nhận một phương án.

**Architecture:** Mở rộng planner và checkpoint incident hiện có; xác thực từng phương án độc lập, giữ danh sách trong pending decision. Mobile dùng API thật và giao diện hiện tại để so sánh thay đổi.

**Tech Stack:** FastAPI, Pydantic, LangGraph, Expo, React Native, TypeScript, Bun.

**Spec:** `docs/use-cases/UC-04-incident.md`, `docs/report-1-12.md` §5.1 và phương án đã được người dùng đồng ý trong hội thoại.

## Global Constraints

- Giữ theme hiện tại; không thêm dependency, không đổi provider hay schema lưu trữ.
- Mỗi phương án qua validator UC-02; không sửa slot hoàn thành hoặc đặt chỗ xác nhận, không vượt địa điểm/chuyến đi.
- Chỉ áp dụng sau xác nhận; giữ OCC, resume, checkpoint và không bịa chi phí hoặc dữ liệu.
- Backend trước, cập nhật OpenAPI/client nếu contract thay đổi; không đưa mục 5.2 vào phạm vi.
- Sau mỗi task chạy kiểm tra, báo đầu ra và hướng dẫn manual test cho người dùng, rồi commit riêng các file thuộc task; giữ nguyên thay đổi ngoài phạm vi.

## Review Focus

- Kết quả planner trùng nhau: loại trùng theo nội dung lịch, không theo ID.
- Không có hoặc chỉ có một phương án hợp lệ: không dựng dữ liệu giả; thông báo rõ.
- Dời sang ngày có slot được bảo vệ: bảo toàn slot và tuyến liên quan.
- Mất mạng hoặc mở lại: giữ đúng phương án đã lưu, không tạo lại.
- Xác nhận đồng thời hoặc phiên bản cũ: một thành công, còn lại 409.

## Task 1: Nhiều phương án hợp lệ trong ngày bị ảnh hưởng

**Files:** Modify `apps/backend/src/modules/trip/incident_service.py`, `apps/backend/tests/test_incident_service.py`, `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx`, `apps/mobile/tests/IncidentReportScreen.test.tsx`, `docs/use-cases/UC-04-incident.md`.

**Interfaces:** Consumes `IncidentService.report`, `_generate_option`, `IncidentOption` và `PendingDecision.options`. Produces 1–3 phương án hợp lệ, khác nhau, tương thích DTO hiện tại; resume và choose giữ contract cũ.

**Acceptance:** Thử các chiến lược thay điểm, dời giờ và giảm hoạt động phù hợp loại sự cố; tối đa ba lần sinh có giới hạn, lọc trùng theo ngày/POI/giờ và chỉ lưu phương án đã kiểm tra. Một ứng viên sai không làm mất ứng viên hợp lệ; lỗi provider không được che giấu như thành công nếu không còn kết quả. Giữ nguyên lịch cũ khi thất bại. Mobile hiển thị số phương án và trạng thái chỉ có một phương án, dùng style hiện tại.

- [ ] Thêm test backend với planner giả trả các lịch hợp lệ khác nhau, lịch trùng, lịch sai và lỗi provider; kiểm tra số lượng, validator, bảo vệ slot và trạng thái cũ.
- [ ] Chạy `cd apps/backend && uv run --locked python -m unittest tests.test_incident_service -v`; xác nhận test mới thất bại trước khi sửa.
- [ ] Mở rộng tạo phương án trong `IncidentService` theo chiến lược có giới hạn; tái sử dụng `_generate_option` và các kiểm tra hiện có, không cho phép thay đổi đặt chỗ.
- [ ] Thêm test mobile cho nhiều thẻ, chọn thẻ thứ hai và thông báo một phương án; cập nhật UI bằng token hiện tại.
- [ ] Chạy lại test backend và `cd apps/mobile && bun run test`; kiểm tra đạt, cập nhật UC-04 theo hành vi thực tế.
- [ ] Manual: mở lịch trình có ít nhất một slot chưa hoàn thành, báo mưa và chọn slot; kiểm tra thẻ hiển thị khác nhau hoặc giải thích chỉ có một, chọn phương án thứ hai nếu có, xác nhận lịch chỉ đổi sau xác nhận. Thoát trước xác nhận và mở lại để kiểm tra lựa chọn còn nguyên.
- [ ] Báo người dùng kết quả, dữ liệu thử và giới hạn quan sát; commit riêng `feat: generate distinct incident alternatives`.

## Task 2: Dời hoạt động sang ngày khác trong chuyến

**Files:** Modify `apps/backend/src/modules/trip/incident_service.py`, `apps/backend/tests/test_incident_service.py`, `apps/backend/tests/integration/test_incident_api.py`, `docs/use-cases/UC-04-incident.md`.

**Interfaces:** Consumes phương án Task 1 và `_preserves_scope`, `IncidentService.choose`; produces phương án dời sang ngày tiếp theo trong cùng chuyến khi hợp lệ, với phạm vi ngày được xác định và kiểm tra lại khi chọn.

**Acceptance:** Chỉ dời khi có ngày tiếp theo; cả hai ngày được planner và validator xử lý, các ngày khác giữ nguyên. Không sửa slot đã hoàn thành hoặc đặt chỗ xác nhận; không tạo slot trùng. Không mở rộng ngày kết thúc chuyến hoặc tự điều chỉnh đặt chỗ.

- [ ] Viết test dời ngày thành công, ngày cuối không dời, ngày đích có slot bảo vệ, sai destination và chọn lại sau resume; kiểm tra ngày không liên quan không đổi.
- [ ] Chạy `cd apps/backend && uv run --locked python -m unittest tests.test_incident_service -v`; xác nhận test mới thất bại.
- [ ] Điều chỉnh chuẩn bị replan, kiểm tra phạm vi khi sinh và khi chọn để bao gồm chính xác ngày nguồn và ngày đích; giữ đầy đủ bảo vệ và OCC.
- [ ] Chạy lại test backend; chạy integration incident theo hướng dẫn `apps/backend/AGENTS.md` nếu có cơ sở dữ liệu thử nghiệm, báo rõ nếu không có.
- [ ] Manual: dùng chuyến ít nhất hai ngày, báo sự cố tại ngày đầu; nếu có phương án dời ngày, kiểm tra ngày/giờ và các slot đã hoàn thành trước khi chọn, xác nhận rồi xem lại cả hai ngày. Thử ngày cuối và xác nhận không có lịch ngoài chuyến.
- [ ] Báo đầu ra và kết quả manual có thể tái hiện; commit riêng `feat: support incident alternatives across trip days`.

## Task 3: So sánh thay đổi rõ ràng và kiểm chứng đầu-cuối

**Files:** Modify `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx`, `apps/mobile/src/features/incident/screens/IncidentReportScreen.styles.ts`, `apps/mobile/tests/IncidentReportScreen.test.tsx`; nếu cần contract mới, modify `apps/backend/src/modules/trip/incident_dto.py`, `apps/mobile/openapi.json`, `apps/mobile/src/api/generated/schema.ts`, test backend và `docs/design/contracts.md`.

**Interfaces:** Consumes `IncidentDecision.options`, lịch cũ và lịch trong từng `IncidentOption`; produces thẻ so sánh hiển thị thay đổi, thời gian, chi phí và ảnh hưởng đặt chỗ, không thay đổi hành vi xác nhận.

**Acceptance:** Phân biệt rõ thay điểm/dời/bỏ hoạt động bằng dữ liệu thực; hiển thị ngày, giờ, chi phí chưa xác minh khi null và trạng thái đặt chỗ được bảo vệ. Tương thích quyết định cũ và giữ theme, accessibility và trạng thái lỗi.

- [ ] Thêm test mobile cho thay điểm, dời ngày, bỏ slot, null cost, một phương án và lựa chọn sau resume.
- [ ] Chạy `cd apps/mobile && bun run test`; xác nhận test mới thất bại.
- [ ] Cập nhật thẻ so sánh dựa trên dữ liệu thật, dùng component/token sẵn có; chỉ bổ sung DTO nếu dữ liệu hiện có không đủ, sau đó chạy `bun run api:generate`.
- [ ] Chạy `bun run lint`, `bun run typecheck`, `bun run api:check-generated`, `bun run test` trong mobile; chạy backend format, lint, mypy, unit tests và eval UC-04 theo lệnh D-12; ghi rõ phần không chạy và lý do.
- [ ] Manual: so sánh các thẻ trên màn hình hẹp và rộng, kiểm tra theme, hỗ trợ đọc màn hình, null cost, quay lại, đóng/mở app, chọn phương án và cập nhật lịch. Thử xác nhận từ phiên cũ để thấy thông báo tải lại.
- [ ] Báo người dùng đầu ra, dữ liệu cần chuẩn bị và từng bước manual; commit riêng `feat: clarify incident alternative comparison`.
