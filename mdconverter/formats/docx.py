from __future__ import annotations

import re
import zipfile
from pathlib import Path

import mammoth
import mammoth.documents as mdoc
import mammoth.transforms as mtr
from bs4 import BeautifulSoup

from ..mdtext import finalize
from ..result import Conversion, ConversionError
from .html import html_to_markdown

_MONO = ("consolas", "courier", "mono", "menlo", "cascadia", "lucida console", "code", "inconsolata")

# Nomes internos dos estilos do Word (iguais em qualquer idioma da interface).
_STYLE_MAP = "\n".join(
    ["p[style-name='Title'] => h1:fresh",
     "p[style-name='Subtitle'] => p:fresh",
     "p[style-name='TOC Heading'] => !",
     "p[style-name='HTML Preformatted'] => pre:separator('\\n')",
     "p[style-name='Code'] => pre:separator('\\n')",
     "p[style-name='ALLtoMD Code Block'] => pre:separator('\\n')",
     "r[style-name='ALLtoMD Code'] => code"]
    + [f"p[style-name='toc {n}'] => !" for n in range(1, 10)]
    + [f"p[style-name='TOC {n}'] => !" for n in range(1, 10)]
)


def _is_mono(font: str | None) -> bool:
    return bool(font) and any(h in font.lower() for h in _MONO)


def _run_text(run: mdoc.Run) -> str:
    return "".join(child.value for child in mtr.get_descendants_of_type(run, mdoc.Text))


def _mark_code_paragraph(paragraph: mdoc.Paragraph) -> mdoc.Paragraph:
    runs = [r for r in mtr.get_descendants_of_type(paragraph, mdoc.Run) if _run_text(r).strip()]
    if runs and all(_is_mono(r.font) for r in runs) and paragraph.style_name in (None, "Normal", "Plain Text"):
        return paragraph.copy(style_name="ALLtoMD Code Block")
    return paragraph


def _mark_code_run(run: mdoc.Run) -> mdoc.Run:
    if _is_mono(run.font):
        return run.copy(style_name="ALLtoMD Code")
    return run


def _transform(document: mdoc.Document) -> mdoc.Document:
    document = mtr.paragraph(_mark_code_paragraph)(document)
    return mtr.run(_mark_code_run)(document)


def _footnotes(html: str) -> str:
    """Notas do mammoth ([1] + lista com setas) viram notas de rodape do Markdown."""
    if "footnote-" not in html and "endnote-" not in html:
        return html
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.select('a[href^="#footnote-"], a[href^="#endnote-"]'):
        if a.get("href", "").startswith(("#footnote-ref", "#endnote-ref")):
            continue
        num = re.sub(r"\D", "", a.get("href", ""))
        kind = "n" if "endnote" in a.get("href", "") else ""
        target = a.find_parent("sup") or a
        target.replace_with(f"[^{kind}{num}]")
    for li in soup.select('li[id^="footnote-"], li[id^="endnote-"]'):
        for back in li.select('a[href^="#footnote-ref"], a[href^="#endnote-ref"]'):
            back.decompose()
        num = re.sub(r"\D", "", li.get("id", ""))
        kind = "n" if li.get("id", "").startswith("endnote") else ""
        text = " ".join(li.get_text(" ", strip=True).split())
        p = soup.new_tag("p")
        p.string = f"[^{kind}{num}]: {text}"
        li.replace_with(p)
    for ol in soup.find_all("ol"):
        if not ol.find("li") and ol.find("p"):
            ol.unwrap()
    return str(soup)


def convert_docx(path: Path) -> Conversion:
    if not zipfile.is_zipfile(path):
        raise ConversionError(
            "Não é um .docx válido. Se for um .doc antigo renomeado, abra no Word e use "
            "Salvar como > Documento do Word (.docx).")
    try:
        with path.open("rb") as f:
            result = mammoth.convert_to_html(
                f, style_map=_STYLE_MAP, transform_document=_transform,
                convert_image=mammoth.images.img_element(lambda image: {"alt": image.alt_text or ""}))
    except KeyError as exc:
        raise ConversionError("O arquivo .docx está incompleto ou corrompido.") from exc
    md = html_to_markdown(_footnotes(result.value), path.stem)
    if not md.strip() or md.strip() == f"# {path.stem}":
        raise ConversionError("O documento Word está vazio.")
    return Conversion(finalize(md), "")
