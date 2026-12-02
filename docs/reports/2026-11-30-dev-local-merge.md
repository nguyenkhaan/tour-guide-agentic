# Merge dev vào local — 30/11/2026

## Phạm vi và trạng thái Git

Nhánh làm việc: `dev`. Đã merge `origin/dev` tại `90a2b2d` (PR #139), sau đó bổ sung `63cefc7` (PR #140) theo yêu cầu tiếp tục lấy dev mới nhất. Hai merge commit local là `5eef8a7` và `ef7d195`; `63cefc7` là ancestor của HEAD. Không push hoặc đóng issue/PR.

Các thay đổi #64 và phần resolve vẫn ở working tree, chưa stage/commit. Cấu hình `.vscode/settings.json` và gold Companion đã được duyệt được đối chiếu hash, giữ nguyên. Hai snapshot không bị xóa:

- `0491b7dc0284a39f8c83397ec292907c37e263ef`: toàn bộ local trước merge.
- `fadd79eac4544806d1e1d211111ceccb89bc7a79`: bản đã ghép #139/#64, trước merge giọng nói.

Các file untracked trùng tên với dev được giữ tại `tasks/dev-merge-snapshots/`. Test trace local được giữ dưới tên `apps/mobile/tests/TraceRunSummary.test.tsx`; test phân trang từ dev vẫn ở tên gốc. Các checklist release trong `tasks/plan.md` và `tasks/todo.md` của dev không bị thay bằng checklist #64 cũ.

## Cách resolve

- Giữ các route, UI và contract incident/booking/memory mới của dev cùng instrumentation, summary API và quyền kỹ thuật #64.
- Theo lựa chọn người dùng, viewer giữ chọn chuyến đi/lần chạy và keyset paging của dev, hiển thị thêm tool/reviewer/retry/cache/token/chi phí #64. Mỗi item trang thêm `summary` là DTO đã che, dùng chung projection với summary API; không trả raw payload. Tổng chi phí lấy từ summary API thay vì cộng một trang. Run-only query tiếp tục có đường summary riêng.
- Giữ kiểm tra catalog theo dữ liệu hiện hành; giữ lifecycle migration toàn bộ phiên bản mới từ dev và regression target/idempotency local. Weather double được đặt ở provider boundary; không thay ngưỡng validator hoặc quyền tool.
- Giữ cả quyết định STT/TTS của dev và trace #64 trong conflict tài liệu. Cài đúng hai dependency voice đã khóa bằng `bun install --frozen-lockfile`, không sửa package/lockfile.
- Sau stash, generated TypeScript đổi CRLF/LF. Đã regenerate bằng script repo và đối chiếu nội dung chuẩn hóa với bản đã test; không sửa generated bằng tay.

## Kiểm chứng

| Kiểm tra | Kết quả |
| --- | --- |
| Backend format/lint/mypy | Pass, 265 source files |
| CI trên bản #139/#64 | Exit 0; 14 nhóm backend, tổng 1.101 test (nhóm lớn 895); mobile 60 suites/496 test |
| Backend sau merge #140 | Hash toàn bộ các file backend đã test không đổi; snapshot đối chiếu tại `tasks/dev-merge-backend-before-voice.json` |
| Regression nền | 99/99 pass; migration, catalog, lodging, eval, itinerary và incident |
| Trace UI | 24/24 pass, gồm metadata trên cả hai trang và giữ nội dung trang trước khi tải thêm |
| PostgreSQL thật | 37/37 pass, 231.092 giây; trace summary/paging/isolation/TTL, incident và booking; schema `integration_test` |
| Playwright trên bản cuối có voice | 10/10 pass, khoảng 1 phút; mobile/tablet, hai destination, retry/503/401 và JWT/owner isolation |
| HTTP integration trên bản cuối | 7/7 pass, 27 assertions |
| Mobile typecheck/lint/generated trên bản cuối | Pass; contract drift đã được kiểm lại sau regenerate |
| Mobile Jest trên bản cuối có voice | 64/64 suites, 533/533 test pass; chạy tuần tự trong 68.979 giây |
| Secret scan cuối | Pass |

Một lượt Jest chạy cùng Playwright bị timeout 5 giây ở test trạng thái unavailable của itinerary. Chạy riêng toàn module sau đó đạt 57/57; toàn bộ Jest chạy tuần tự đạt 533/533. Không đổi timeout hoặc assertion. Kết quả phù hợp với tải của lượt chạy đồng thời; không quy thành lỗi tính năng khi chưa có bằng chứng. Lượt kiểm toàn bộ mobile tuần tự được ghi ở `tasks/dev-merge-mobile-final.log`; log lượt timeout được giữ riêng tại `tasks/dev-merge-mobile-concurrent-timeout.log`.

Log kiểm chứng khác: `tasks/dev-merge-ci.log`, `tasks/dev-merge-postgres.log`, `tasks/dev-merge-playwright-final.log`, `tasks/dev-merge-http-final.log`, `tasks/dev-merge-secrets-final.log`.

## Giới hạn

PR `dev → main` #10 không có GitHub checks được báo cáo; kết quả trên là chạy local, không phải trạng thái Actions mới. Không chạy release gate `run-ci.sh --all`: máy có Bun 1.4.4 thay vì 1.3.14 và generated artifacts còn chưa commit, đều là điều kiện của gate từ dev; không hạ gate để tuyên bố đạt. Đã chạy riêng các nhóm DB/HTTP/Playwright liên quan như bảng trên. Không kiểm micro/audio trên thiết bị native thật hoặc chất lượng live provider.
