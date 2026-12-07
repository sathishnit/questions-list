# Questions List

A clean Markdown collection of Mathematics questionnaire chapters (Chapters 1–14) with vector SVG geometry diagrams, printed answers, and a local web viewer for browsing and printing chapter-wise.

## Structure

- [questions.md](./questions.md) — Index of all chapters and question counts.
- [chapters/](./chapters/) — Clean chapter-wise Markdown files (watermarks, page headers, and footers removed).
- [diagrams/](./diagrams/) — Vector SVG figures referenced by Chapters 8 and 9.
- [app/](./app/) — Local web viewer (`server.py` + `static/index.html`) with KaTeX math rendering, SVG diagrams, answer toggle, search filter, and print support.
- [scripts/generate_pdfs.py](./scripts/generate_pdfs.py) — Optional script to export chapters to PDF via headless Chrome.

## Run the Local Web App

```bash
python3 app/server.py --host 0.0.0.0 --port 8765
```

Then open http://127.0.0.1:8765 on this machine or `http://<your-wifi-ip>:8765` (for example `http://192.168.43.157:8765`) from another device on the same Wi-Fi network. Use **Teacher name (footer)…** to add a teacher name to the chapter footer, **Download .md** to download the chapter Markdown with that footer included for sharing, **Print Chapter** to print directly from the browser (sidebar and controls are automatically hidden in print layout), or **Hide Answers** to print blank practice sheets.
