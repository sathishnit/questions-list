# Questions List

A clean Markdown collection of Mathematics questionnaire chapters (Chapters 1–8) with vector SVG geometry diagrams, answers, and a chapter-wise PDF generator.

## Structure

- [questions.md](./questions.md) — Index of all chapters and question counts.
- [chapters/](./chapters/) — Clean chapter-wise Markdown files (watermarks, page headers, and footers removed).
- [diagrams/](./diagrams/) — Vector SVG figures referenced by Chapter 8.
- [scripts/generate_pdfs.py](./scripts/generate_pdfs.py) — Script to convert each chapter Markdown file into a chapter-wise PDF in `pdfs/`.
- [pdfs/](./pdfs/) — Generated chapter-wise PDF files.

## Generate Chapter-Wise PDFs

```bash
python3 scripts/generate_pdfs.py
```

Optional flags:

- `--chapter chapter-08-similar-triangles.md` — Generate PDF for a single chapter file.
- `--output-dir pdfs` — Specify a custom output directory.
- `--keep-html` — Keep intermediate HTML files alongside the PDFs for debugging.
