#!/usr/bin/env python3
"""Generate chapter-wise PDFs from Markdown question files using headless Chrome."""

from __future__ import annotations

import argparse
import base64
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

LATEX_SYMBOLS = {
    r"\alpha": "α",
    r"\beta": "β",
    r"\gamma": "γ",
    r"\phi": "ϕ",
    r"\Delta": "Δ",
    r"\triangle": "△",
    r"\angle": "∠",
    r"\parallel": "∥",
    r"\neq": "≠",
    r"\le": "≤",
    r"\ge": "≥",
    r"\pm": "±",
    r"\times": "×",
    r"\cup": "∪",
    r"\cap": "∩",
    r"\subseteq": "⊆",
    r"\subset": "⊂",
    r"\in": "∈",
    r"\dots": "…",
    r"\ldots": "…",
    r"\cdot": "·",
    r"\circ": "°",
    r"\{": "{",
    r"\}": "}",
    r"\ ": "&nbsp;",
}

CSS = """
@page {
  size: A4;
  margin: 18mm 16mm 18mm 16mm;
}

* {
  box-sizing: border-box;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.55;
  color: #1a1a1a;
  margin: 0;
  padding: 0;
}

h1 {
  font-size: 18pt;
  font-weight: 700;
  color: #0f172a;
  border-bottom: 2px solid #1e293b;
  padding-bottom: 6pt;
  margin: 0 0 14pt 0;
}

h2 {
  font-size: 12.5pt;
  font-weight: 700;
  color: #1e293b;
  background: #f1f5f9;
  border-left: 4px solid #334155;
  padding: 4pt 10pt;
  margin: 16pt 0 10pt 0;
  page-break-after: avoid;
}

h3 {
  font-size: 11pt;
  font-weight: 600;
  margin: 12pt 0 6pt 0;
  page-break-after: avoid;
}

ol, ul {
  margin: 0 0 8pt 0;
  padding-left: 20pt;
}

li {
  margin-bottom: 7pt;
  break-inside: avoid;
}

li > p {
  margin: 0 0 3pt 0;
}

ul.sublist {
  list-style-type: none;
  padding-left: 14pt;
  margin-top: 3pt;
  margin-bottom: 4pt;
}

ul.sublist li {
  margin-bottom: 2.5pt;
}

p {
  margin: 0 0 6pt 0;
}

.ans-line {
  display: inline-block;
  margin-top: 2pt;
  padding: 1pt 6pt;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 3pt;
  font-size: 9.8pt;
}

.diagram-wrap {
  margin: 6pt 0 4pt 0;
  break-inside: avoid;
}

.diagram-wrap img {
  max-width: 240pt;
  height: auto;
  display: block;
}

/* Math typography */
.math {
  font-family: "Times New Roman", Georgia, Cambria, serif;
  font-size: 11pt;
  white-space: nowrap;
}

.math-block {
  display: block;
  text-align: center;
  margin: 8pt 0;
}

.math var {
  font-style: italic;
}

.math .op {
  font-style: normal;
  margin: 0 1.5pt;
}

.math .frac {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  vertical-align: middle;
  margin: 0 2pt;
  font-size: 92%;
  line-height: 1.05;
}

.math .frac .num {
  padding: 0 2pt 1.5pt 2pt;
  border-bottom: 1px solid #1a1a1a;
}

.math .frac .den {
  padding: 1.5pt 2pt 0 2pt;
}

.math .sqrt {
  display: inline-flex;
  align-items: stretch;
  vertical-align: middle;
}

.math .sqrt-sign {
  font-size: 112%;
  line-height: 1;
  margin-right: 0.5pt;
}

.math .sqrt-tall .sqrt-sign {
  font-size: 185%;
  line-height: 0.85;
  margin-right: 1pt;
}

.math .radicand {
  border-top: 1px solid #1a1a1a;
  padding: 1pt 2pt 0 1.5pt;
}

.math sup, .math sub {
  font-size: 74%;
  line-height: 0;
}

code {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 9.5pt;
  background: #f1f5f9;
  padding: 1pt 3pt;
  border-radius: 2pt;
}
"""


def _read_braced(expr: str, pos: int) -> tuple[str, int]:
    """Read a {...} group or a single token starting at pos."""
    while pos < len(expr) and expr[pos].isspace():
        pos += 1
    if pos >= len(expr):
        return "", pos
    if expr[pos] == "{":
        depth = 1
        start = pos + 1
        pos += 1
        while pos < len(expr) and depth > 0:
            if expr[pos] == "\\" and pos + 1 < len(expr):
                pos += 2
                continue
            if expr[pos] == "{":
                depth += 1
            elif expr[pos] == "}":
                depth -= 1
            pos += 1
        return expr[start : pos - 1], pos
    if expr[pos] == "\\":
        m = re.match(r"\\[A-Za-z]+|\\.", expr[pos:])
        if m:
            return m.group(0), pos + len(m.group(0))
    return expr[pos], pos + 1


def _render_latex_inner(expr: str) -> str:
    """Convert a subset of LaTeX math into clean styled HTML."""
    out: list[str] = []
    i = 0
    n = len(expr)

    while i < n:
        ch = expr[i]

        if ch.isspace():
            if out and not out[-1].endswith(" "):
                out.append(" ")
            i += 1
            continue

        if ch == "\\":
            if expr.startswith(r"\frac", i) and (i + 5 == n or not expr[i + 5].isalpha()):
                num, i = _read_braced(expr, i + 5)
                den, i = _read_braced(expr, i)
                out.append(
                    f'<span class="frac"><span class="num">{_render_latex_inner(num)}</span>'
                    f'<span class="den">{_render_latex_inner(den)}</span></span>'
                )
                continue

            if expr.startswith(r"\sqrt", i) and (i + 5 == n or not expr[i + 5].isalpha()):
                rad, i = _read_braced(expr, i + 5)
                rad_html = _render_latex_inner(rad)
                sqrt_cls = "sqrt sqrt-tall" if 'class="frac"' in rad_html else "sqrt"
                out.append(
                    f'<span class="{sqrt_cls}"><span class="sqrt-sign">√</span>'
                    f'<span class="radicand">{rad_html}</span></span>'
                )
                continue

            if expr.startswith(r"\text", i) and (i + 5 == n or not expr[i + 5].isalpha()):
                txt, i = _read_braced(expr, i + 5)
                out.append(f'<span class="op">{html.escape(txt)}</span>')
                continue

            if expr.startswith(r"\log", i) and (i + 4 == n or not expr[i + 4].isalpha()):
                out.append('<span class="op">log</span>')
                i += 4
                continue

            if expr.startswith(r"\left", i):
                i += 5
                continue
            if expr.startswith(r"\right", i):
                i += 6
                continue

            matched = False
            for cmd, sym in sorted(LATEX_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
                if expr.startswith(cmd, i):
                    next_pos = i + len(cmd)
                    if cmd[1:].isalpha() and next_pos < n and expr[next_pos].isalpha():
                        continue
                    out.append(sym)
                    i = next_pos
                    matched = True
                    break
            if matched:
                continue

            m = re.match(r"\\([A-Za-z]+|.)", expr[i:])
            if m:
                out.append(html.escape(m.group(1)))
                i += len(m.group(0))
                continue

        if ch == "^":
            sup, i = _read_braced(expr, i + 1)
            if sup.strip() == r"\circ":
                out.append("°")
            else:
                out.append(f"<sup>{_render_latex_inner(sup)}</sup>")
            continue

        if ch == "_":
            sub, i = _read_braced(expr, i + 1)
            out.append(f"<sub>{_render_latex_inner(sub)}</sub>")
            continue

        if ch in "{}":
            i += 1
            continue

        if ch.isalpha():
            out.append(f"<var>{html.escape(ch)}</var>")
            i += 1
            continue

        if ch == "-":
            out.append("−")
            i += 1
            continue

        if ch in "+=<>":
            out.append(f" {html.escape(ch)} ")
            i += 1
            continue

        out.append(html.escape(ch))
        i += 1

    return "".join(out)


def render_inline(text: str, base_dir: Path) -> str:
    """Render inline Markdown (images, math, code, bold, italics) to HTML."""
    tokens: list[str] = []

    def stash(html_fragment: str) -> str:
        idx = len(tokens)
        tokens.append(html_fragment)
        return f"\x00TOK{idx}\x00"

    # Inline images ![alt](path)
    def repl_img(match: re.Match[str]) -> str:
        alt = html.escape(match.group(1))
        rel_path = match.group(2).strip()
        img_path = (base_dir / rel_path).resolve()
        if img_path.suffix.lower() == ".svg" and img_path.exists():
            encoded = base64.b64encode(img_path.read_bytes()).decode("ascii")
            src = f"data:image/svg+xml;base64,{encoded}"
        else:
            src = img_path.as_uri()
        return stash(f'<div class="diagram-wrap"><img src="{src}" alt="{alt}"/></div>')

    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", repl_img, text)

    # Display math $$...$$
    def repl_block_math(match: re.Match[str]) -> str:
        rendered = _render_latex_inner(match.group(1).strip())
        return stash(f'<span class="math math-block">{rendered}</span>')

    text = re.sub(r"\$\$(.+?)\$\$", repl_block_math, text, flags=re.DOTALL)

    # Inline math $...$
    def repl_inline_math(match: re.Match[str]) -> str:
        rendered = _render_latex_inner(match.group(1).strip())
        return stash(f'<span class="math">{rendered}</span>')

    text = re.sub(r"\$([^$\n]+?)\$", repl_inline_math, text)

    # Inline code `...`
    text = re.sub(
        r"`([^`]+)`",
        lambda m: stash(f"<code>{html.escape(m.group(1))}</code>"),
        text,
    )

    # Escape remaining plain text before applying bold/italic formatting
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", escaped)

    # Restore stashed tokens
    for idx, frag in enumerate(tokens):
        escaped = escaped.replace(f"\x00TOK{idx}\x00", frag)

    return escaped


def format_line_html(line: str, base_dir: Path) -> str:
    """Format a line inside a question item, highlighting Ans. lines."""
    stripped = line.strip()
    rendered = render_inline(stripped, base_dir)
    if stripped.startswith("**Ans.**"):
        return f'<div class="ans-line">{rendered}</div>'
    return rendered


def markdown_to_html(md_text: str, base_dir: Path, title: str) -> str:
    """Convert chapter Markdown into a standalone HTML document."""
    lines = md_text.splitlines()
    body: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Headings
        if stripped.startswith("# "):
            body.append(f"<h1>{render_inline(stripped[2:].strip(), base_dir)}</h1>")
            i += 1
            continue
        if stripped.startswith("## "):
            body.append(f"<h2>{render_inline(stripped[3:].strip(), base_dir)}</h2>")
            i += 1
            continue
        if stripped.startswith("### "):
            body.append(f"<h3>{render_inline(stripped[4:].strip(), base_dir)}</h3>")
            i += 1
            continue

        # Ordered list block
        m_ord = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m_ord:
            start_num = int(m_ord.group(1))
            body.append(f'<ol start="{start_num}">')
            while i < n:
                cur = lines[i].strip()
                m_item = re.match(r"^(\d+)\.\s+(.*)$", cur)
                if not m_item:
                    break
                item_parts = [format_line_html(m_item.group(2), base_dir)]
                sub_items: list[str] = []
                i += 1
                while i < n:
                    nxt_raw = lines[i]
                    nxt = nxt_raw.strip()
                    if not nxt:
                        # Look ahead: continue item if next non-empty line is indented
                        j = i + 1
                        while j < n and not lines[j].strip():
                            j += 1
                        if j < n and (lines[j].startswith("   ") or lines[j].startswith("\t")):
                            i += 1
                            continue
                        break
                    if re.match(r"^(\d+)\.\s+", nxt) or nxt.startswith("#"):
                        break
                    if re.match(r"^\s*-\s+", nxt_raw):
                        if sub_items == [] and item_parts:
                            pass
                        sub_txt = re.sub(r"^\s*-\s+", "", nxt_raw).strip()
                        sub_items.append(f"<li>{format_line_html(sub_txt, base_dir)}</li>")
                        i += 1
                        continue
                    if nxt_raw.startswith("   ") or nxt_raw.startswith("\t"):
                        if sub_items:
                            item_parts.append(f'<ul class="sublist">{"".join(sub_items)}</ul>')
                            sub_items = []
                        item_parts.append(f"<div>{format_line_html(nxt, base_dir)}</div>")
                        i += 1
                        continue
                    break

                if sub_items:
                    item_parts.append(f'<ul class="sublist">{"".join(sub_items)}</ul>')

                body.append(f'<li>{"".join(item_parts)}</li>')
            body.append("</ol>")
            continue

        # Unordered list block
        if re.match(r"^[-*]\s+", stripped):
            body.append("<ul>")
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                item_txt = re.sub(r"^[-*]\s+", "", lines[i].strip())
                body.append(f"<li>{format_line_html(item_txt, base_dir)}</li>")
                i += 1
            body.append("</ul>")
            continue

        # Paragraph
        para_lines = [stripped]
        i += 1
        while i < n and lines[i].strip() and not lines[i].strip().startswith("#") and not re.match(r"^(\d+\.|[-*])\s+", lines[i].strip()):
            para_lines.append(lines[i].strip())
            i += 1
        body.append(f"<p>{render_inline(' '.join(para_lines), base_dir)}</p>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>{html.escape(title)}</title>
  <style>{CSS}</style>
</head>
<body>
{''.join(body)}
</body>
</html>
"""


def render_pdf(html_path: Path, pdf_path: Path, chrome_bin: Path, user_data_dir: Path) -> None:
    """Invoke headless Chrome to print an HTML file to PDF."""
    cmd = [
        str(chrome_bin),
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        f"--user-data-dir={user_data_dir}",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not pdf_path.exists():
        raise RuntimeError(
            f"Chrome failed for {html_path.name} (exit {res.returncode}): {res.stderr.strip()}"
        )


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Generate chapter-wise PDFs from Markdown files.")
    parser.add_argument(
        "--chapters-dir",
        type=Path,
        default=project_root / "chapters",
        help="Directory containing chapter .md files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "pdfs",
        help="Output directory for generated PDF files.",
    )
    parser.add_argument(
        "--chapter",
        type=str,
        default=None,
        help="Optional single chapter filename (or stem) to convert.",
    )
    parser.add_argument(
        "--chrome-bin",
        type=Path,
        default=Path(DEFAULT_CHROME_BIN),
        help="Path to Google Chrome executable.",
    )
    parser.add_argument(
        "--keep-html",
        action="store_true",
        help="Save intermediate HTML files in the output directory.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not args.chrome_bin.exists():
        print(f"Error: Chrome binary not found at {args.chrome_bin}", file=sys.stderr)
        return 1

    if not args.chapters_dir.exists():
        print(f"Error: Chapters directory not found at {args.chapters_dir}", file=sys.stderr)
        return 1

    md_files = sorted(args.chapters_dir.glob("*.md"))
    if args.chapter:
        target = args.chapter.removesuffix(".md")
        md_files = [p for p in md_files if p.stem == target or p.name == args.chapter]

    if not md_files:
        print("Error: No matching chapter Markdown files found.", file=sys.stderr)
        return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        for md_file in md_files:
            md_text = md_file.read_text(encoding="utf-8")
            html_doc = markdown_to_html(md_text, md_file.parent, md_file.stem)
            html_out = (args.output_dir if args.keep_html else tmp_path) / f"{md_file.stem}.html"
            html_out.write_text(html_doc, encoding="utf-8")

            pdf_out = args.output_dir / f"{md_file.stem}.pdf"
            chrome_profile = tmp_path / "chrome_profile"
            chrome_profile.mkdir(exist_ok=True)
            render_pdf(html_out, pdf_out, args.chrome_bin, chrome_profile)
            print(f"Generated: {pdf_out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
