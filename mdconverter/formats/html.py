from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup, Tag
from markdownify import STRIP, MarkdownConverter

from ..mdtext import finalize, render_table
from ..result import Conversion
from .text import decode_bytes

_DROP = ("script", "style", "noscript", "template", "svg", "canvas", "iframe", "object", "embed",
         "nav", "button", "select", "input", "textarea", "head")


def _language(el: Tag) -> str:
    for node in (el, el.find("code")):
        if isinstance(node, Tag):
            for cls in node.get("class") or []:
                m = re.match(r"(?:language|lang)-(\w[\w+-]*)", cls)
                if m:
                    return m.group(1)
    return ""


class _Converter(MarkdownConverter):
    def convert_img(self, el, text, parent_tags):  # noqa: ANN001 - assinatura do markdownify
        alt = " ".join((el.get("alt") or "").split())
        return f"[Imagem: {alt}]" if alt else ""

    def convert_a(self, el, text, parent_tags):  # noqa: ANN001
        href = (el.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:")) or "_parent" in parent_tags:
            return text
        return super().convert_a(el, text, parent_tags)

    def convert_table(self, el, text, parent_tags):  # noqa: ANN001
        rows = _table_rows(el, self)
        return "\n\n" + render_table(rows) + "\n\n" if rows else ""


def _cell_markdown(cell: Tag, conv: _Converter) -> str:
    md = conv.convert(cell.decode_contents()).strip()
    return re.sub(r"\n{2,}", "\n", md)


def _span(value: object, cap: int) -> int:
    try:
        return max(1, min(int(str(value).strip()), cap))
    except (TypeError, ValueError):
        return 1


def _table_rows(table: Tag, conv: _Converter) -> list[list[str]]:
    """Grade da tabela HTML com colspan/rowspan expandidos (rowspan repete o texto)."""
    trs = [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]
    grid: list[list[str]] = []
    carry: dict[int, tuple[str, int]] = {}
    for r, tr in enumerate(trs):
        cells = tr.find_all(["td", "th"], recursive=False)
        header = r == 0 or bool(cells) and all(c.name == "th" for c in cells)
        row: list[str] = []

        def fill_carry() -> None:
            while len(row) in carry:
                text, left = carry.pop(len(row))
                if left > 1:
                    carry[len(row)] = (text, left - 1)
                row.append(text)

        for cell in cells:
            fill_carry()
            text = _cell_markdown(cell, conv)
            colspan = _span(cell.get("colspan"), 50)
            rowspan = _span(cell.get("rowspan"), 500)
            for k in range(colspan):
                if rowspan > 1:
                    carry[len(row)] = (text, rowspan - 1)
                row.append(text if k == 0 or header else "")
        fill_carry()
        grid.append(row)
    return grid


def html_to_markdown(html: str, title: str | None = None) -> str:
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:  # noqa: BLE001 - lxml ausente ou HTML muito quebrado
        soup = BeautifulSoup(html, "html.parser")
    page_title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup.find_all(_DROP):
        tag.decompose()
    body = soup.body or soup
    conv = _Converter(heading_style="ATX", bullets="-", escape_asterisks=False, escape_underscores=False,
                      escape_misc=False, code_language_callback=_language, strip_document=STRIP)
    md = conv.convert_soup(body)
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    heading = title or page_title
    if heading and not re.match(r"^# ", md):
        md = f"# {heading}\n\n{md}"
    return md


def convert_html(path: Path) -> Conversion:
    raw = path.read_bytes()
    md = html_to_markdown(decode_bytes(raw, html=True), path.stem)
    return Conversion(finalize(md), "")
