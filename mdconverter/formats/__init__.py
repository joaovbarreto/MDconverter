"""Registro dos formatos: extensao -> conversor."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..result import Conversion

Converter = Callable[[Path], Conversion]


def _pdf(path: Path) -> Conversion:
    from ..pdf import convert_pdf

    return convert_pdf(path)


def _image(path: Path) -> Conversion:
    from dataclasses import replace

    from ..pdf import convert_pdf
    from ..pdf.ocr import available, image_to_pdf
    from ..result import ConversionError

    if not available():
        raise ConversionError("O modelo de OCR (tessdata/por.traineddata) não foi encontrado nesta instalação.")
    try:
        data = image_to_pdf(path)
    except Exception as exc:  # noqa: BLE001 - o Pillow levanta varios tipos
        raise ConversionError("Não consegui abrir a imagem: o arquivo está corrompido ou num formato incomum.") from exc
    result = convert_pdf(path, data)
    pages = result.details.split()[0]
    details = "imagem lida por OCR" if pages == "1" else f"imagem com {pages} quadros lida por OCR"
    return replace(result, details=details, warnings=[w for w in result.warnings if "OCR" not in w])


def _docx(path: Path) -> Conversion:
    from .docx import convert_docx

    return convert_docx(path)


def _pptx(path: Path) -> Conversion:
    from .pptx import convert_pptx

    return convert_pptx(path)


def _xlsx(path: Path) -> Conversion:
    from .xlsx import convert_xlsx

    return convert_xlsx(path)


def _delimited(path: Path) -> Conversion:
    from .delimited import convert_delimited

    return convert_delimited(path)


def _html(path: Path) -> Conversion:
    from .html import convert_html

    return convert_html(path)


def _txt(path: Path) -> Conversion:
    from .text import convert_txt

    return convert_txt(path)


def _rtf(path: Path) -> Conversion:
    from .text import convert_rtf

    return convert_rtf(path)


def _eml(path: Path) -> Conversion:
    from .email import convert_eml

    return convert_eml(path)


CONVERTERS: dict[str, Converter] = {
    ".pdf": _pdf,
    ".docx": _docx, ".docm": _docx, ".dotx": _docx,
    ".pptx": _pptx, ".pptm": _pptx,
    ".xlsx": _xlsx, ".xlsm": _xlsx,
    ".csv": _delimited, ".tsv": _delimited,
    ".html": _html, ".htm": _html, ".xhtml": _html,
    ".txt": _txt, ".log": _txt,
    ".rtf": _rtf,
    ".eml": _eml,
    ".png": _image, ".jpg": _image, ".jpeg": _image, ".tif": _image, ".tiff": _image, ".bmp": _image,
    ".gif": _image, ".webp": _image,
}

# Formatos conhecidos que ainda nao convertemos, com a saida para o usuario.
UNSUPPORTED = {
    ".doc": "Word 97-2003 (.doc): abra no Word e use Salvar como > .docx.",
    ".xls": "Excel 97-2003 (.xls): abra no Excel e use Salvar como > .xlsx.",
    ".ppt": "PowerPoint 97-2003 (.ppt): abra no PowerPoint e use Salvar como > .pptx.",
    ".msg": "E-mail do Outlook (.msg): no Outlook, use Arquivo > Salvar como > .html e coloque o .html aqui.",
    ".odt": "OpenDocument (.odt): abra no Word/LibreOffice e salve como .docx.",
    ".ods": "OpenDocument (.ods): abra no Excel/LibreOffice e salve como .xlsx.",
    ".odp": "OpenDocument (.odp): abra no PowerPoint/LibreOffice e salve como .pptx.",
    ".pages": "Pages: exporte como Word (.docx) ou PDF.",
    ".numbers": "Numbers: exporte como Excel (.xlsx).",
    ".key": "Keynote: exporte como PowerPoint (.pptx) ou PDF.",
    ".zip": "Arquivo compactado (.zip): extraia o conteúdo nesta pasta.",
    ".rar": "Arquivo compactado (.rar): extraia o conteúdo nesta pasta.",
    ".7z": "Arquivo compactado (.7z): extraia o conteúdo nesta pasta.",
}


def converter_for(path: Path) -> Converter | None:
    return CONVERTERS.get(path.suffix.lower())


def supported_extensions() -> list[str]:
    return sorted(CONVERTERS)
