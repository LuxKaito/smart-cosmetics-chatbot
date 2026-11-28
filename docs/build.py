# /// script
# requires-python = ">=3.11"
# dependencies = ["markdown>=3.7", "playwright>=1.50", "pypdf>=5"]
# ///
"""Dựng tài liệu của repo: ảnh sơ đồ và file PDF.

    uv run docs/build.py              # tất cả
    uv run docs/build.py images       # chỉ sơ đồ:  docs/images/src/*.html -> docs/images/*.png
    uv run docs/build.py pdf          # chỉ PDF:    docs/bao-cao-du-an.md (báo cáo tổng hợp), 1-…, 2-…, 3-…, 4-….md -> .pdf cùng tên

In bằng Chrome hoặc Edge có sẵn trên máy (qua Playwright) nên không phải tải thêm trình duyệt: HTML/CSS giữ đúng dấu
tiếng Việt, bảng tự ngắt trang, có số trang.
"""
import asyncio
import re
import sys
from pathlib import Path

import markdown

DOCS = Path(__file__).resolve().parent
DIAGRAMS = DOCS / "images" / "src"
PDF_SOURCES = ("bao-cao-du-an.md", "1-cai-dat-va-van-hanh.md", "2-huong-dan-su-dung.md", "3-cong-nghe-va-luong-chay.md",
               "4-luong-chay-chi-tiet.md")

CSS = """
@page { size: A4; margin: 14mm 12mm 16mm 12mm; }
:root { --ink:#1a1f2b; --muted:#5b6478; --line:#dde2ea; --accent:#9c3a5c; --accent-soft:#fbeef3; --head-bg:#f6f2f5; --code-bg:#f6f8fa; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", "Segoe UI Emoji", system-ui, sans-serif; font-size: 10pt; line-height: 1.5; color: var(--ink);
       margin: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }

.cover { page-break-after: always; padding-top: 55mm; text-align: center; }
.cover h1 { font-size: 26pt; line-height: 1.25; color: var(--accent); border: 0; margin: 0 0 6mm; }
.cover .sub { font-size: 12pt; color: var(--muted); margin-bottom: 20mm; }
.cover .meta { display: inline-block; text-align: left; font-size: 10pt; color: var(--muted); border-top: 2px solid var(--line); padding-top: 5mm; }

.toc-wrap { page-break-after: always; }
.toc-wrap > h2 { margin-top: 0; }
.toc ul { list-style: none; padding-left: 0; margin: 0; }
.toc ul ul { padding-left: 8mm; }
.toc li { margin: 1.2mm 0; }
.toc a { text-decoration: none; color: var(--ink); }
.toc > ul > li > a { font-weight: 600; }
.toc ul ul a { color: var(--muted); font-size: 9.5pt; }

h1, h2, h3, h4 { font-weight: 650; line-height: 1.3; break-after: avoid; }
h1 { font-size: 19pt; color: var(--accent); border-bottom: 2.5px solid var(--accent); padding-bottom: 2mm; margin: 0 0 5mm; }
h2 { font-size: 14pt; color: var(--accent); border-bottom: 1px solid var(--line); padding-bottom: 1.6mm; margin: 9mm 0 3.5mm; }
h3 { font-size: 11.5pt; margin: 6mm 0 2.5mm; color: #3a2c3f; }
h4 { font-size: 10.5pt; margin: 4mm 0 2mm; }
p { margin: 0 0 3mm; orphans: 2; widows: 2; }
a { color: var(--accent); }
img { max-width: 100%; border: 1px solid var(--line); border-radius: 3px; margin: 2mm 0 4mm; }

table { width: 100%; border-collapse: collapse; margin: 3mm 0 5mm; font-size: 8.8pt; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th, td { border: 1px solid var(--line); padding: 1.8mm 2.2mm; text-align: left; vertical-align: top; overflow-wrap: break-word; }
th:first-child, td:first-child { min-width: 24mm; }
th { background: var(--head-bg); font-weight: 650; }
tbody tr:nth-child(even) { background: #fcfafb; }

code { font-family: Consolas, "Cascadia Mono", monospace; font-size: 8.8pt; background: var(--code-bg); padding: 0.4mm 1.1mm; border-radius: 2px; }
pre { background: var(--code-bg); border: 1px solid var(--line); border-left: 3px solid var(--accent); border-radius: 3px;
      padding: 3mm; margin: 3mm 0 5mm; overflow: hidden; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: 8.4pt; line-height: 1.35; white-space: pre; }
pre.mid code { font-size: 7pt; line-height: 1.3; }
pre.wide code { font-size: 5.6pt; line-height: 1.2; }

blockquote { margin: 0 0 4mm; padding: 2.5mm 4mm; background: var(--accent-soft); border-left: 3px solid var(--accent); font-size: 9.2pt; }
blockquote p { margin: 0 0 1.5mm; }
blockquote p:last-child { margin: 0; }
ul, ol { margin: 0 0 4mm; padding-left: 6mm; }
li { margin: 1mm 0; }
strong { font-weight: 650; }
"""

PAGE = """<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><title>{title}</title><style>{css}</style></head><body>
<div class="cover"><h1>{title}</h1><div class="sub">{subtitle}</div><div class="meta">{meta}</div></div>
<div class="toc-wrap"><h2>Mục lục</h2><div class="toc">{toc}</div></div>
{body}
</body></html>
"""


def shrink_wide_code(html: str) -> str:
    """Thu nhỏ chữ của khối mã có dòng dài để nó không tràn khỏi trang A4."""
    def repl(match: re.Match) -> str:
        longest = max((len(line) for line in re.sub(r"<[^>]+>", "", match.group(1)).splitlines()), default=0)
        cls = "wide" if longest > 110 else "mid" if longest > 84 else ""
        return match.group(0).replace("<pre>", f'<pre class="{cls}">', 1) if cls else match.group(0)
    return re.sub(r"<pre>(.*?)</pre>", repl, html, flags=re.S)


def to_html(md_path: Path) -> tuple[str, str]:
    """(trang HTML, tiêu đề). Dòng `# ...` đầu file là tiêu đề; các dòng `> ...` ngay sau nó lên trang bìa."""
    lines = md_path.read_text(encoding="utf-8").splitlines()
    title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("#") else md_path.stem
    cover, i = [], 1
    while i < len(lines) and (lines[i].startswith(">") or not lines[i].strip()):
        if lines[i].startswith(">"):
            cover.append(lines[i].lstrip("> ").strip())
        i += 1
    converter = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"],
                                  extension_configs={"toc": {"toc_depth": "2-3"}})
    body = shrink_wide_code(converter.convert("\n".join(lines[i:])))
    inline = markdown.Markdown()

    def span(text: str) -> str:
        return inline.reset().convert(text).replace("<p>", "").replace("</p>", "")

    page = PAGE.format(title=title, css=CSS, subtitle=span(cover[0]) if cover else "", meta="<br>".join(span(c) for c in cover[1:]),
                       toc=converter.toc, body=body)
    return page, title


async def open_browser(playwright):
    for channel in ("chrome", "msedge"):
        try:
            return await playwright.chromium.launch(channel=channel)
        except Exception:
            continue
    return await playwright.chromium.launch()


async def build_images(browser) -> None:
    for source in sorted(DIAGRAMS.glob("*.html")):
        target = DOCS / "images" / f"{source.stem}.png"
        page = await browser.new_page(viewport={"width": 1680, "height": 900}, device_scale_factor=2)
        await page.goto(source.as_uri(), wait_until="networkidle")
        await page.locator(".page").screenshot(path=str(target))
        await page.close()
        print(f"✅ images/{target.name} — {target.stat().st_size / 1024:.0f} KB")


async def build_pdfs(browser) -> None:
    from pypdf import PdfReader

    for name in PDF_SOURCES:
        md_path = DOCS / name
        html, title = to_html(md_path)
        html_path = md_path.with_suffix(".html")          # cạnh file .md để ảnh đường dẫn tương đối hiện đúng
        html_path.write_text(html, encoding="utf-8")
        footer = ('<div style="width:100%;font-size:7.5pt;color:#5b6478;font-family:Segoe UI,sans-serif;padding:0 12mm;'
                  f'display:flex;justify-content:space-between;"><span>{title}</span>'
                  '<span>Trang <span class="pageNumber"></span>/<span class="totalPages"></span></span></div>')
        try:
            page = await browser.new_page()
            await page.goto(html_path.as_uri(), wait_until="networkidle")
            pdf_path = md_path.with_suffix(".pdf")
            await page.pdf(path=str(pdf_path), format="A4", print_background=True, display_header_footer=True,
                           header_template="<div></div>", footer_template=footer,
                           margin={"top": "14mm", "bottom": "16mm", "left": "12mm", "right": "12mm"})
            await page.close()
        finally:
            html_path.unlink(missing_ok=True)
        print(f"✅ {pdf_path.name} — {len(PdfReader(str(pdf_path)).pages)} trang, {pdf_path.stat().st_size / 1024:.0f} KB")


async def main(what: str) -> None:
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await open_browser(playwright)
        if what in ("all", "images"):
            await build_images(browser)
        if what in ("all", "pdf"):
            await build_pdfs(browser)
        await browser.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    if target not in ("all", "images", "pdf"):
        sys.exit(__doc__)
    asyncio.run(main(target))
