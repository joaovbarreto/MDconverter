from __future__ import annotations

import re
from pathlib import Path

from ..mdtext import finalize
from ..result import Conversion, ConversionError

_META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.IGNORECASE)


def decode_bytes(raw: bytes, html: bool = False) -> str:
    """UTF-8 (com ou sem BOM); senao cp1252, o padrao do Excel/Bloco de Notas no Windows em portugues."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    candidates = ["utf-8-sig"]
    if html:
        m = _META_CHARSET.search(raw[:4096])
        if m:
            candidates.insert(0, m.group(1).decode("ascii", "ignore"))
    candidates += ["cp1252", "latin-1"]
    for enc in candidates:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


def convert_txt(path: Path) -> Conversion:
    text = decode_bytes(path.read_bytes()).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise ConversionError("O arquivo de texto está vazio.")
    return Conversion(finalize(f"# {path.stem}\n\n{text}"), "")


def convert_rtf(path: Path) -> Conversion:
    from striprtf.striprtf import rtf_to_text

    raw = path.read_bytes()
    if not raw.lstrip().startswith(b"{\\rtf"):
        raise ConversionError("O arquivo não é um RTF válido.")
    m = re.search(rb"\\ansicpg(\d+)", raw[:2048])
    encoding = f"cp{m.group(1).decode()}" if m else "cp1252"
    try:
        text = rtf_to_text(raw.decode("latin-1"), encoding=encoding, errors="replace")
    except LookupError:
        text = rtf_to_text(raw.decode("latin-1"), encoding="cp1252", errors="replace")
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
    if not text:
        raise ConversionError("O RTF não tem texto.")
    return Conversion(finalize(f"# {path.stem}\n\n{text}"), "")
