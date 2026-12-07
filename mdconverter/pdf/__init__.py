"""PDF -> Markdown pensado para leitura por LLMs."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from ..mdtext import finalize
from ..result import Conversion, ConversionError
from .blocks import (HYPHEN_JOIN, Assembler, body_size_of, column_rights, doc_stats, merge_pages,
                     normalize_numbered_headings)
from .extract import (Graphics, add_font_votes, assign_vector_bullets, build_lines, extract_raw, mono_fonts,
                      page_graphics)
from .layout import (aligned_field_tables, build_rows, find_furniture, key_value_lists, reading_order,
                     split_side_labels)
from .model import Block, Line, Table
from .ocr import ocr_page
from .render import SUP_CLOSE, SUP_OPEN, render_blocks
from .tables import build_cards, build_tables, table_candidates

if hasattr(pymupdf, "no_recommend_layout"):
    pymupdf.no_recommend_layout()
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


def _open(path: Path, data: bytes | None = None) -> pymupdf.Document:
    try:
        doc = pymupdf.open("pdf", data) if data is not None else pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001 - o PyMuPDF levanta varios tipos
        raise ConversionError("O arquivo não é um PDF válido ou está corrompido.") from exc
    if doc.needs_pass and not doc.authenticate(""):
        raise ConversionError(
            "O PDF está protegido por senha. Abra-o, salve uma cópia sem senha "
            "(Imprimir > Microsoft Print to PDF) e rode de novo.")
    if doc.page_count == 0:
        raise ConversionError("O PDF não tem nenhuma página.")
    return doc


def _page_ranges(numbers: list[int]) -> str:
    parts = []
    start = prev = numbers[0]
    for n in numbers[1:] + [None]:  # type: ignore[list-item]
        if n is not None and n == prev + 1:
            prev = n
            continue
        parts.append(f"{start}" if start == prev else f"{start}–{prev}")
        if n is not None:
            start = prev = n
    return ", ".join(parts)


def convert_pdf(path: Path, data: bytes | None = None) -> Conversion:
    doc = _open(path, data)
    try:
        raw_pages = []
        votes: dict[str, list[int]] = {}
        heights: list[float] = []
        scanned: list[int] = []
        read_by_ocr: list[int] = []
        garbled: list[int] = []
        for pno, page in enumerate(doc):
            graphics = page_graphics(page)
            raw, unreadable = extract_raw(page)
            visible = sum(1 for chars in raw for ch in chars if not ch.c.isspace())
            if visible < 20:
                area = page.rect.width * page.rect.height or 1
                covered = sum(r.width * r.height for r in graphics.images)
                if covered >= 0.3 * area:
                    ocr_lines, ocr_height = ocr_page(page)
                    if ocr_lines:
                        read_by_ocr.append(pno + 1)
                        raw_pages.append((ocr_lines, Graphics(), []))
                        heights.append(ocr_height)
                        continue
                    scanned.append(pno + 1)
            add_font_votes(raw, votes)
            if unreadable > 30 and unreadable > 0.3 * max(1, visible):
                garbled.append(pno + 1)
            cands = table_candidates(page, graphics.table_area, graphics.drawings)
            graphics.drawings = []
            if cands and graphics.code_bg:
                boxes = [pymupdf.Rect(c.x0, c.y0, c.x1, c.y1) for c in cands]
                graphics.code_bg = [(r, rounded) for r, rounded in graphics.code_bg
                                    if rounded or not any(b.intersects(r) for b in boxes)]
            raw_pages.append((raw, graphics, cands))
            heights.append(page.rect.height)
        n_pages = doc.page_count
    finally:
        doc.close()

    mono = mono_fonts(votes)
    pages_lines: list[list[Line]] = []
    pages_tables: list[list[Table]] = []
    for pno, (raw, graphics, cands) in enumerate(raw_pages):
        lines = build_lines(raw, pno, graphics, mono)
        assign_vector_bullets(lines, graphics.bullets)
        tables, used = build_tables(cands, lines, pno, graphics.hrules)
        cards, used_cards = build_cards(graphics.boxes, [ln for ln in lines if id(ln) not in used], pno)
        tables += cards
        used |= used_cards
        pages_lines.append([ln for ln in lines if id(ln) not in used])
        pages_tables.append(tables)
    del raw_pages

    if len(scanned) == n_pages:
        raise ConversionError(
            "Este arquivo é só imagem e o OCR não reconheceu texto nele (imagem muito pequena, borrada "
            "ou sem texto). Se possível, escaneie de novo com mais resolução (300 dpi).")
    if not any(pages_lines) and not any(pages_tables):
        raise ConversionError("O PDF não tem texto que possa ser extraído.")

    drop = find_furniture(pages_lines, heights, body_size_of(pages_lines))
    pages_lines = [[ln for ln in lines if id(ln) not in d] for lines, d in zip(pages_lines, drop)]
    body = body_size_of(pages_lines)

    pages_rows = []
    for lines, tables in zip(pages_lines, pages_tables):
        rows = build_rows(reading_order(lines, tables), body)
        pages_rows.append(aligned_field_tables(key_value_lists(split_side_labels(rows))))
    stats = doc_stats(pages_rows, body)
    assembler = Assembler(stats)
    pages_blocks: list[list[Block]] = []
    for pno, rows in enumerate(pages_rows):
        blocks = assembler.page(rows, column_rights(rows))
        pages_blocks.append(blocks)
    blocks = merge_pages(pages_blocks, set(scanned), set(read_by_ocr))
    normalize_numbered_headings(blocks)
    footnotes = {b.marker for b in blocks if b.kind == "footnote"}

    parts = render_blocks(blocks, footnotes)
    if not any(b.kind == "heading" and b.level == 1 for b in blocks):
        parts.insert(0, f"# {path.stem}")
    warnings = []
    if read_by_ocr:
        warnings.append(f"Páginas lidas por OCR (confira nomes e números): {_page_ranges(read_by_ocr)}.")
    if scanned:
        warnings.append(f"Páginas digitalizadas em que o OCR não achou texto: {_page_ranges(scanned)}.")
    if garbled:
        warnings.append(f"Páginas com fonte sem mapeamento de caracteres (texto pode sair ilegível): "
                        f"{_page_ranges(garbled)}.")
    plural = "página" if n_pages == 1 else "páginas"
    markdown = _resolve_hyphens("\n\n".join(parts))
    markdown = re.sub(SUP_OPEN + r"(\d+)" + SUP_CLOSE,
                      lambda m: f"[^{m.group(1)}]" if m.group(1) in footnotes else f"^{m.group(1)}", markdown)
    return Conversion(finalize(markdown), f"{n_pages} {plural}", warnings)


_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


def _resolve_hyphens(text: str) -> str:
    """Hifen de fim de linha: some se a palavra inteira aparece no documento sem hifen."""
    if HYPHEN_JOIN not in text:
        return text
    vocab = set(_WORD.findall(text.replace(HYPHEN_JOIN, " ").lower()))

    def fix(m: re.Match[str]) -> str:
        left, right = m.group(1), m.group(2)
        if (left + right).lower() in vocab and f"{left}-{right}".lower() not in vocab:
            return left + right
        return f"{left}-{right}"

    text = re.sub(r"([^\W\d_]+)-" + HYPHEN_JOIN + r"([^\W\d_]+)", fix, text)
    return text.replace(HYPHEN_JOIN, "")
