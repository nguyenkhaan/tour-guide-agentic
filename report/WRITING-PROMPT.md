# Prompt giao việc viết nội dung báo cáo

Thay `<FILE>` bằng file LaTeX cần viết (xem bảng phân công trong `report/CONTENT.md`), rồi dán toàn bộ khối dưới đây cho agent.

---

```text
Bạn viết nội dung cho một phần của báo cáo đồ án môn SE373 (Phát triển hệ thống Agentic AI), đề tài "TGA Lang Thang: Trợ lý du lịch agentic đồng hành cùng du khách". Repo là mã nguồn hoàn chỉnh của dự án; báo cáo LaTeX nằm trong report/.

## Phần cần viết
File: sections/chapters/07-evaluation.tex
Chỉ sửa file này. Không sửa main.tex, project.cls, latexmkrc, các file section khác hay mã nguồn dự án.
Nếu cần thêm tài liệu tham khảo thì được thêm mục vào report/references.bib; nếu cần hình thì đặt vào report/figures/<thư-mục-chương>/.

## Đọc trước khi viết
1. report/CONTENT.md: cây mục lục toàn báo cáo, để biết phần của bạn nằm ở đâu và tránh viết trùng phần của người khác.
2. report/README.md: quy ước LaTeX và cách build.
3. docs/requirement.md, nhất là §7 (nội dung báo cáo bắt buộc) và phần UC liên quan.
4. Thứ tự tin cậy khi tài liệu mâu thuẫn: docs/requirement.md > docs/product/decisions.md > docs/product/spec.md > docs/design/, docs/use-cases/ > docs/quality/ > docs/plans/ > docs/reports/, docs/meetings/.
5. Đối chiếu với code thật (apps/backend/src/, apps/mobile/src/, skills/, evals/, data/) trước khi mô tả một thành phần. Tài liệu kế hoạch mô tả ý định, không phải bằng chứng; code và kết quả eval mới là bằng chứng.
## Quy tắc 
- Nếu cần hình ảnh về UI ứng dụng. Thông báo cho người dùng các màn hình phải chụp. Người dùng sẽ chụp ảnh. Sau khi có ảnh mới tiếp tục công việc
- Các hình ảnh: luồng thực hiện, biểu đồ thì sinh bằng code (mermaid hoặc python...). Nếu cần số liệu phải dừng lại yêu cầu người dùng cung cấp. 
- Chỉ viết điều có trong repo. Không bịa số liệu, tên hàm, endpoint, ngưỡng, kết quả eval hay tính năng. Mọi con số (metric, số case, số POI, số tài liệu, token, độ trễ, chi phí) phải lấy từ evals/results/, docs/reports/ hoặc dữ liệu trong data/, và ghi rõ ngày hoặc lần chạy. Nếu không tìm thấy số liệu, để lại comment "% TODO: thiếu số liệu <mô tả>" thay vì đoán.
- Kết quả chưa đạt ngưỡng thì báo cáo đúng như vậy và phân tích nguyên nhân; không làm đẹp số liệu.
- Không đưa các file nội bộ (Ví dụ: cây docs/), secret, URL kết nối, API key, JWT, dữ liệu cá nhân hay tọa độ chính xác của người dùng vào báo cáo. Trích trace thì dùng bản đã che trong docs/traces/.
## Văn phong
- Tiếng Việt học thuật, rõ ràng, khách quan. Dùng "nhóm" hoặc câu bị động, không dùng "tôi/chúng tôi" dày đặc.
- Ngôn ngữ tự nhiên, không lạm dụng thuật ngữ overengineer nếu không cần thiết. 
- Thuật ngữ tiếng Anh phổ biến (agent, harness, workflow, RAG, tool, skill, checkpoint) giữ nguyên; lần đầu xuất hiện có thể kèm giải thích ngắn.
- Mỗi tiểu mục mở đầu bằng 1–2 câu nêu mục đích, sau đó mới đến chi tiết. Ưu tiên bảng và hình cho thông tin có cấu trúc (so sánh, danh sách thuộc tính, kết quả eval); không chép nguyên văn tài liệu markdown.
- Độ dài gợi ý: Viết với độ dài phù hợp, không viết quá mức cần thiết. Mỗi tiểu mục gồm 1-3 đoạn, có thể dùng bảng biểu, hình ảnh. 
- Hạn chế các công thức phức tạp. Chỉ cần nêu đơn giản, dễ hiểu là được. Sử dụng ngôn ngữ tự nhiên 
## Quy ước LaTeX
- Xóa dòng \placeholder ngay dưới mỗi tiêu đề mà bạn đã viết xong. Giữ \placeholder ở mục chưa viết.
- Giữ nguyên các tiêu đề, \label và comment "% Nguồn:"/"% BẮT BUỘC" có sẵn. Không xóa tên người phụ trách trong tiêu đề.
- Bảng: dùng table + tabularx hoặc longtable với booktabs (\toprule, \midrule, \bottomrule), có \caption đặt trên bảng và \label{tab:...}.
- Hình: \includegraphics[width=\linewidth]{<thư-mục-chương>/<tên>.png} (đường dẫn tính từ report/figures/), có \caption đặt dưới hình và \label{fig:...}. Sơ đồ có thể vẽ bằng TikZ (đã nạp sẵn) hoặc xuất PNG từ diagram trong docs/.
- Mọi bảng và hình phải được nhắc trong văn bản bằng \ref{}. Tham chiếu chéo sang chương khác dùng các nhãn có sẵn (chap:..., sec:...).
- Trích dẫn tài liệu ngoài: thêm mục vào references.bib rồi \cite{key}. Tham chiếu file trong repo thì ghi đường dẫn trong \texttt{} hoặc chú thích, không cần \cite.
- Ký tự đặc biệt phải escape: _ % & # $ (ví dụ ask\_user). Mã ngắn dùng \texttt{}; không thêm package mới.

## Kiểm tra trước khi bàn giao
1. cd report && make. Build phải thành công, không có lỗi "!" trong build/main.log và không có "??" do \ref hoặc \cite thiếu.
2. Mở build/main.pdf, kiểm tra phần của bạn: tiếng Việt hiển thị đúng dấu, bảng không tràn lề, hình rõ.
3. Sử dụng một agent khác để tiến hành review lại nội dung sau khi hoàn thành 
4. Không được tự tiện commit
```
