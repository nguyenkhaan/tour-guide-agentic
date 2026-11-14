# Thiết kế hoàn thiện phần corpus Claude còn dang dở

**Ngày:** 2026-11-14  
**Phạm vi:** Tiếp quản phần corpus song ngữ Đà Lạt và Nha Trang từ bàn giao Claude, giữ nguyên các bài đã hoàn chỉnh.

## Mục đích

Hoàn tất đúng phần Claude chưa làm xong để mỗi điểm đến đạt cổng tối thiểu 60 tài liệu hợp lệ, đồng thời không viết lại các bài đã được loader chấp nhận và người dùng xác nhận có chất lượng tốt.

## Mục tiêu

- Gộp các nguồn mới trong scratchpad vào `data/sources/inventory.yaml`, chỉ chuyển sang `approved` sau khi kiểm tra URL, nhà xuất bản, giấy phép và phạm vi dữ kiện.
- Hoàn thiện nhóm `nt-d`: POI Nha Trang 005–010 bằng tiếng Việt và tiếng Anh, cùng năm bài chủ đề thành phố.
- Tạo `di-lai-giao-thong.vi.md` cho Đà Lạt và hoàn thiện hai bài chung cũ còn quá ngắn (`doi-tien`, `phong-tuc-trang-phuc`).
- Đối chiếu năm thay đổi thực tế được bàn giao với `pois.yaml`; dữ kiện biến động không còn chắc chắn phải về `null` và trạng thái `unverified` thay vì giữ giá/giờ cũ.
- Loader toàn corpus không bỏ qua file nào; mỗi điểm đến có ít nhất 60 tài liệu được nhận.

## Không làm

- Không viết lại các bài Claude đã hoàn chỉnh và loader đã nhận.
- Không thêm dependency, đổi schema corpus, API, workflow narration hoặc upload Qdrant.
- Không tự xác nhận giá, giờ mở cửa hay trạng thái hoạt động nếu nguồn hiện thời không đủ chắc chắn.

## Cách thực hiện

Giữ nguyên loader và schema hiện có. Dùng loader để phân loại file hợp lệ; chỉ sửa nguồn bị thiếu, bài cũ/dở và file chưa tồn tại. Nội dung mới tuân theo `corpus-brief.md`: văn xuôi do nhóm biên soạn, mỗi phần tự đủ ngữ cảnh, không có giá/giờ, có mục nguồn tham khảo, và front matter khớp tuyệt đối với inventory.

Nguồn mới sẽ ghi `reviewer: "codex"` để phản ánh đúng người thực hiện kiểm tra trong lượt này. Nguồn đóng/proprietary chỉ được dùng để đối chiếu dữ kiện công khai; văn bản corpus vẫn là `team_authored` với `document_license: "CC BY-SA 4.0"`.

## Tiêu chí hoàn thành

- `scripts/validate_sources.py` hợp lệ.
- `scripts.prepare_corpus` chạy toàn bộ không có dòng `Skipped`.
- Đà Lạt và Nha Trang đều có ít nhất 60 tài liệu hợp lệ.
- Test corpus/retrieval liên quan vượt qua; secret scan không phát hiện dữ liệu nhạy cảm.
- `pois.yaml` không còn khẳng định giá/giờ đã xác minh cho địa điểm được nguồn hiện thời xác nhận là đóng cửa hoặc không mở công cộng.
