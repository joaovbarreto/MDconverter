from __future__ import annotations

import zipfile
from pathlib import Path

from ..mdtext import finalize, markdown_link, render_table
from ..result import Conversion, ConversionError


def _shape_alt(shape) -> str:  # noqa: ANN001 - objetos do python-pptx
    try:
        return (shape._element.nvXxPr.cNvPr.get("descr") or "").strip()  # noqa: SLF001
    except AttributeError:
        return ""


def _address(run) -> str | None:  # noqa: ANN001
    try:
        return run.hyperlink.address
    except Exception:  # noqa: BLE001 - relacao de link quebrada no arquivo
        return None


def _paragraph_text(p) -> str:  # noqa: ANN001
    """Texto do paragrafo com os hyperlinks como [texto](endereco)."""
    groups: list[list] = []
    for r in p.runs:
        address = _address(r)
        if groups and groups[-1][0] == address:
            groups[-1][1] += r.text
        else:
            groups.append([address, r.text])
    if not any(address for address, _ in groups):
        return "".join(r.text for r in p.runs)
    out = []
    for address, text in groups:
        core = text.strip()
        if address and core:
            text = text[: len(text) - len(text.lstrip())] + markdown_link(core, address) + text[len(text.rstrip()):]
        out.append(text)
    return "".join(out)


def _cell_text(cell) -> str:  # noqa: ANN001
    paragraphs = cell.text_frame.paragraphs
    if not any(_address(r) for p in paragraphs for r in p.runs):
        return cell.text
    return "\n".join(_paragraph_text(p) for p in paragraphs)


def _text_frame(frame, bullets: bool) -> list[str]:  # noqa: ANN001
    out = []
    for p in frame.paragraphs:
        text = _paragraph_text(p).strip() or p.text.strip()
        if not text:
            continue
        level = p.level or 0
        if bullets or level > 0:
            out.append("  " * level + "- " + text)
        else:
            out.append(text)
    return out


def _shapes(shapes, parts: list[str], skip=None) -> None:  # noqa: ANN001
    from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

    def key(s):  # noqa: ANN001, ANN202
        return ((s.top or 0) // 10000, s.left or 0)

    for shape in sorted(shapes, key=key):
        if skip is not None and shape.shape_id == skip:
            continue
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            _shapes(shape.shapes, parts)
        elif getattr(shape, "has_table", False) and shape.has_table:
            rows = [[_cell_text(cell) for cell in row.cells] for row in shape.table.rows]
            parts.append(render_table(rows))
        elif getattr(shape, "has_chart", False) and shape.has_chart:
            chart = shape.chart
            title = chart.chart_title.text_frame.text if chart.has_title else ""
            parts.append(f"[Gráfico{': ' + title if title else ''}]")
        elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            bullets = False
            if shape.is_placeholder:
                kind = shape.placeholder_format.type
                bullets = kind in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
            lines = _text_frame(shape.text_frame, bullets)
            if lines:
                parts.append("\n".join(lines))
        elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            alt = _shape_alt(shape)
            if alt:
                parts.append(f"[Imagem: {alt}]")


def convert_pptx(path: Path) -> Conversion:
    from pptx import Presentation

    if not zipfile.is_zipfile(path):
        raise ConversionError(
            "Não é um .pptx válido. Se for um .ppt antigo, abra no PowerPoint e use "
            "Salvar como > Apresentação do PowerPoint (.pptx).")
    prs = Presentation(str(path))
    parts: list[str] = []
    first_title = ""
    for n, slide in enumerate(prs.slides, 1):
        title_shape = slide.shapes.title
        title = title_shape.text.strip() if title_shape is not None and title_shape.has_text_frame else ""
        first_title = first_title or title
        parts.append(f"## Slide {n}" + (f": {title}" if title else ""))
        _shapes(slide.shapes, parts, skip=title_shape.shape_id if title_shape is not None else None)
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ""
            if notes:
                parts.append("**Notas do apresentador:** " + " ".join(notes.split()))
    if not parts:
        raise ConversionError("A apresentação não tem slides.")
    total = len(prs.slides)
    md = f"# {path.stem}\n\n" + "\n\n".join(parts)
    return Conversion(finalize(md), f"{total} slide" + ("s" if total != 1 else ""))
