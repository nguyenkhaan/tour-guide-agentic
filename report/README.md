# Báo cáo SE373: TGA Lang Thang

Mã nguồn LaTeX của báo cáo đồ án môn SE373 (Phát triển hệ thống Agentic AI), dựng từ mẫu `specialized-project` của SVUIT/report-templates. Định dạng giữ nguyên theo mẫu: lớp `memoir` 12pt, font Times (`mathptmx`, mã hóa T5), lề 3/2/2/2 cm, giãn dòng 1.5, bìa khung đôi.

## Build

```bash
cd report
make            # = latexmk, xuất ra build/main.pdf
make watch      # tự build lại khi sửa file
make clean      # xóa file trung gian, giữ PDF
make distclean  # xóa toàn bộ build/
```

Cần TeX Live (hoặc TinyTeX) có pdflatex, latexmk, bibtex và các gói:

```bash
tlmgr install memoir vntex babel-vietnamese babel-english hyphen-vietnamese \
  biblatex csquotes anyfontsize placeins dblfloatfix lineno makecell \
  mathtools caption subfig titlesec fancyhdr pgf rsfs
```

`rsfs` là bắt buộc: `mathptmx` (font Times trong `project.cls`) nạp phông `rsfs10` ngay khi văn bản có công thức, ví dụ `$\ge 30$`. Thiếu gói này, `pdflatex` dừng với lỗi `Font rsfs10 not loadable`. Nếu một lần build bị ngắt giữa chừng, chạy `make distclean` rồi `make` để xoá `main.aux` hỏng.

Tài liệu tham khảo dùng `biblatex` với backend `bibtex` (không cần `biber`). Chuỗi tiếng Việt cho mục tài liệu tham khảo nằm trong `vietnamese.lbx`.

## Cấu trúc

```text
report/
├── main.tex                 # thông tin bìa, thứ tự chương
├── project.cls              # lớp tài liệu (bìa, lề, font, header)
├── references.bib           # tài liệu tham khảo
├── vietnamese.lbx           # chuỗi biblatex tiếng Việt
├── latexmkrc, Makefile      # cấu hình build -> build/
├── sections/
│   ├── front/               # lời cảm ơn, từ viết tắt, tóm tắt
│   └── chapters/            # mở đầu, chương 1-8, kết luận
│       └── 05-use-cases/    # mỗi UC một file
├── figures/<chuong>/        # hình theo chương
└── build/                   # đầu ra (gitignore)
```

## Quy ước viết

- Mỗi file trong `sections/` có comment `% Nguồn:` chỉ tài liệu trong `docs/` cần dùng, và comment `% BẮT BUỘC` cho mục đề bài yêu cầu (`docs/requirement.md` §7).
- `\placeholder` in dòng xám "[Nội dung đang được biên soạn]". Xóa nó khi viết xong mục đó. Khi nộp, đặt `\showplaceholderfalse` trong `main.tex`.
- Hình: `\includegraphics{05-use-cases/uc02-flow.png}`. Đường dẫn tính từ `figures/`.
- Trích dẫn: thêm mục vào `references.bib` rồi `\cite{key}`. Khi các chương đã trích đủ, bỏ `\nocite{*}` trong `main.tex`.
- Nhãn: `chap:`, `sec:`, `fig:`, `tab:`.
