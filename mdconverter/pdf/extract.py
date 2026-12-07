from __future__ import annotations

import statistics
from dataclasses import dataclass, field

import pymupdf

from .model import Char, Line

TEXT_FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP

_MONO_NAME_HINTS = (
    "mono", "courier", "consolas", "menlo", "cascadia", "code", "console", "fixed",
    "typewriter", "inconsolata", "monaco", "lucida sans typewriter", "andale",
)
_BOLD_NAME_HINTS = ("bold", "black", "heavy", "semibold", "demibold", "extrabold", "ultrabold")
_ITALIC_NAME_HINTS = ("italic", "oblique")

# Fontes simbolicas (Symbol/Wingdings) usam a area privada do Unicode para marcadores.
_CHAR_MAP = {
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
    " ": " ", " ": " ", "　": " ", "\t": " ",
    "​": "", "‌": "", "‍": "", "⁠": "", "﻿": "",
    "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st",
    "": "•", "": "▪", "": "□", "": "■", "": "□", "": "❖",
    "": "➢", "": "➢", "": "➢", "": "✓", "": "✗", "": "○",
    "": "•", "": "•", "": "-", "": "—",
}

# Classes de largura (em "em") numa fonte proporcional tipica (Helvetica/Arial): um trecho
# so serve para o teste de monoespacamento se tiver glifos de classes diferentes.
_NARROW = set("fijlrtI.,:;'!|()[]{}\" /-`")
_WIDE = set("mwMWOQGCDHNUA@%")


def _width_class(c: str) -> int:
    if c in _NARROW:
        return 0
    if c in _WIDE:
        return 2
    return 1


def _font_group(font: str) -> str:
    if not font or font.startswith(("Type3", "Unnamed")):
        return "T3"
    return font.split("+", 1)[-1]


def _font_flags(font: str, flags: int) -> tuple[bool, bool, bool]:
    name = font.lower()
    mono = bool(flags & 8) or any(h in name for h in _MONO_NAME_HINTS)
    bold = bool(flags & 16) or any(h in name for h in _BOLD_NAME_HINTS)
    italic = bool(flags & 2) or any(h in name for h in _ITALIC_NAME_HINTS)
    return mono, bold, italic


@dataclass
class Graphics:
    bullets: list[pymupdf.Rect] = field(default_factory=list)
    code_bg: list[tuple[pymupdf.Rect, bool]] = field(default_factory=list)  # (retangulo, cantos arredondados)
    images: list[pymupdf.Rect] = field(default_factory=list)
    drawings: list[dict] = field(default_factory=list)
    table_area: pymupdf.Rect | None = None  # regiao com linhas/retangulos que podem formar tabela
    hrules: list[tuple[float, float, float]] = field(default_factory=list)  # linhas horizontais (x0, x1, y)
    boxes: list[pymupdf.Rect] = field(default_factory=list)  # retangulos preenchidos (cards, caixas)


def page_graphics(page: pymupdf.Page) -> Graphics:
    g = Graphics()
    try:
        drawings = page.get_drawings()
    except Exception:  # noqa: BLE001 - desenhos corrompidos nao impedem o texto
        drawings = []
    if len(drawings) > 20000:
        drawings = []
    # Fundo da pagina e molduras do tamanho do conteudo (comuns em relatorios com tema escuro) nao
    # sao tabelas: com eles, a grade de tabela cobriria a pagina inteira e cortaria palavras.
    page_area = page.rect.width * page.rect.height or 1
    drawings = [d for d in drawings if d["rect"].width * d["rect"].height < 0.4 * page_area]
    g.drawings = drawings
    area = pymupdf.Rect()
    edges = 0
    for d in drawings:
        r = d["rect"]
        w, h = r.width, r.height
        if h <= 1.6 and w >= 15:
            g.hrules.append((r.x0, r.x1, (r.y0 + r.y1) / 2))
        if d.get("fill") is not None and 25 <= h <= 220 and 40 <= w <= 330:
            g.boxes.append(pymupdf.Rect(r))
        if (w >= 8 or h >= 8) and not (w <= 8.5 and h <= 8.5):
            edges += 1
            area |= r
        if (d.get("fill") is not None or d.get("color") is not None) and 1.2 <= w <= 8.5 and 1.2 <= h <= 8.5 \
                and 0.6 <= w / h <= 1.67:
            g.bullets.append(r)
        elif d.get("fill") is not None and 3 <= w <= 10 and h <= 1.5:
            g.bullets.append(r)  # travessao desenhado como marcador ("– item")
        fill = d.get("fill")
        # Fundo de codigo inline: claro e neutro (cinza). Realce do Word e saturado (amarelo, verde...).
        if fill is not None and len(fill) == 3 and 6 <= h <= 24 and w >= 6 and sum(fill) / 3 >= 0.75 \
                and max(fill) - min(fill) <= 0.06:
            rounded = any(item[0] == "c" for item in d.get("items", []))
            g.code_bg.append((r, rounded))
    if edges >= 2 and not area.is_empty:
        g.table_area = (area + (-5, -5, 5, 5)) & page.rect
    try:
        for info in page.get_image_info():
            g.images.append(pymupdf.Rect(info["bbox"]))
    except Exception:  # noqa: BLE001
        pass
    return g


def _uniform_runs(chars: list[Char]) -> list[tuple[list[Char], bool]]:
    """Trechos (mesmo tamanho e familia) com glifos variados, e se os avancos sao todos iguais.

    Avancos iguais em glifos de larguras normalmente diferentes = fonte monoespacada,
    mesmo quando o PDF nao informa nome nem flags (fontes Type3).
    """
    out = []
    i = 0
    n = len(chars)
    while i < n:
        j = i
        group = _font_group(chars[i].font)
        while j + 1 < n and abs(chars[j + 1].size - chars[i].size) < 0.15 and _font_group(chars[j + 1].font) == group:
            j += 1
        run = chars[i:j + 1]
        a, b = 0, len(run)
        while a < b and run[a].c == " ":
            a += 1
        while b > a and run[b - 1].c == " ":
            b -= 1
        core = run[a:b]
        # O avanco do ultimo caractere nao e medido: ele nao conta para a diversidade.
        if len(core) >= 5 and len({_width_class(ch.c) for ch in core[:-1]}) >= 2:
            advances = [core[k + 1].ox - core[k].ox for k in range(len(core) - 1)]
            advances = [x for x in advances if x > 0]
            if len(advances) >= 4:
                med = statistics.median(advances)
                out.append((core, med > 0 and (max(advances) - min(advances)) <= 0.08 * med))
        i = j + 1
    return out


def add_font_votes(raw_lines: list[list[Char]], votes: dict[str, list[int]]) -> None:
    for chars in raw_lines:
        for run, uniform in _uniform_runs(chars):
            for ch in run:
                v = votes.setdefault(ch.font, [0, 0])
                v[0 if uniform else 1] += 1


def mono_fonts(votes: dict[str, list[int]]) -> set[str]:
    return {font for font, (mono, prop) in votes.items() if mono >= 8 and mono >= 3 * prop}


def _split_at_gaps(chars: list[Char]) -> list[list[Char]]:
    """Separa uma linha do PyMuPDF onde ha espacos visuais muito grandes (campos/celulas)."""
    if not chars or all(ch.mono for ch in chars):
        return [chars]
    parts: list[list[Char]] = [[]]
    last_ink: Char | None = None
    for ch in chars:
        if ch.c == " ":
            parts[-1].append(ch)
            continue
        if last_ink is not None:
            gap = ch.x0 - last_ink.x1
            if gap > max(2.5 * ch.size, 24):
                while parts[-1] and parts[-1][-1].c == " ":
                    parts[-1].pop()
                parts.append([])
        parts[-1].append(ch)
        last_ink = ch
    return [p for p in parts if any(not c.c.isspace() for c in p)]


def _insert_missing_spaces(chars: list[Char], word_gap: float = 0.0) -> list[Char]:
    out: list[Char] = []
    for ch in chars:
        if out and ch.c != " " and out[-1].c != " ":
            prev = out[-1]
            gap = ch.x0 - prev.x1
            if gap > max(0.22 * ch.size, word_gap) and not (prev.mono and ch.mono):
                out.append(Char(" ", prev.x1, prev.y0, ch.x0, prev.y1, prev.x1, prev.oy, prev.size,
                                prev.font, prev.bold and ch.bold, False, prev.mono and ch.mono))
        out.append(ch)
    return out


def page_links(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, str]]:
    """Links para fora do documento (sites, e-mails); links internos (sumario) ficam de fora."""
    out = []
    try:
        links = page.get_links()
    except Exception:  # noqa: BLE001 - anotacao quebrada nao impede a conversao
        return out
    for link in links:
        uri = (link.get("uri") or "").strip()
        if link.get("kind") == pymupdf.LINK_URI and uri and not uri.startswith("#"):
            out.append((pymupdf.Rect(link["from"]) + (-1, -1, 1, 1), uri))
    return out


def _assign_links(chars: list[Char], links: list[tuple[pymupdf.Rect, str]]) -> None:
    for ch in chars:
        cx, cy = (ch.x0 + ch.x1) / 2, (ch.y0 + ch.y1) / 2
        for rect, uri in links:
            if rect.x0 <= cx <= rect.x1 and rect.y0 <= cy <= rect.y1:
                ch.link = uri
                break


def extract_raw(page: pymupdf.Page) -> tuple[list[list[Char]], int]:
    """Caracteres de cada linha horizontal da pagina e a quantidade de caracteres ilegiveis."""
    return chars_from_rawdict(page.get_text("rawdict", flags=TEXT_FLAGS), page_links(page))


def chars_from_rawdict(raw: dict, links: list[tuple[pymupdf.Rect, str]]) -> tuple[list[list[Char]], int]:
    out: list[list[Char]] = []
    unreadable = 0
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        for rl in block.get("lines", []):
            dx, dy = rl.get("dir", (1, 0))
            if abs(dy) > 0.05 or dx <= 0:
                continue
            chars: list[Char] = []
            for span in rl.get("spans", []):
                font = span.get("font", "")
                mono, bold, italic = _font_flags(font, span.get("flags", 0))
                sup = bool(span.get("flags", 0) & 1)
                size = span.get("size", 0) or 0
                first_char = len(chars)
                for rc in span.get("chars", []):
                    c = rc["c"]
                    if c == "\ufffd":
                        unreadable += 1
                    if c == "\u00ad":
                        chars.append(Char("\u00ad", *rc["bbox"], *rc["origin"], size, font, bold, italic, mono))
                        continue
                    c = _CHAR_MAP.get(c, c)
                    if not c:
                        continue
                    x0, y0, x1, y1 = rc["bbox"]
                    ox, oy = rc["origin"]
                    w = (x1 - x0) / len(c)
                    for k, part in enumerate(c):
                        chars.append(Char(part, x0 + k * w, y0, x0 + (k + 1) * w, y1, ox + k * w, oy, size,
                                          font, bold, italic, mono))
                if sup:
                    for ch in chars[first_char:]:
                        ch.sup = True
            if chars and not all(ch.c.isspace() or ch.c == "\u00ad" for ch in chars):
                if links:
                    _assign_links(chars, links)
                out.append(chars)
    return out, unreadable


def _collapse_tracking(chars: list[Char]) -> tuple[list[Char], float]:
    """Letras espacadas ("D É F I C I T  D E") viram palavras ("DÉFICIT DE").

    Titulos e rotulos com letter-spacing chegam com um vao regular entre todas as letras (alguns
    geradores, como o WeasyPrint, ainda gravam um espaco em cada vao); o vao entre palavras e
    bem maior. Devolve os caracteres e o vao minimo de palavra, para nao reinserir espacos.
    """
    visible = [ch for ch in chars if ch.c != " "]
    if len(visible) < 4:
        return chars, 0.0
    size = statistics.median(ch.size for ch in visible)
    gaps = [visible[k + 1].x0 - visible[k].x1 for k in range(len(visible) - 1)]
    narrow = sorted(gaps)[len(gaps) // 4]
    if narrow < 0.12 * size:  # texto normal: letras coladas
        return chars, 0.0
    word_gap = max(1.8 * narrow, narrow + 0.25 * size)
    letters = [g for g in gaps if g < word_gap]
    if len(letters) < 3 or len(letters) < 0.6 * len(gaps) or max(letters) - min(letters) > 0.4 * max(narrow, 0.5):
        return chars, 0.0  # vaos irregulares: formula, tabela ou texto comum
    out: list[Char] = [visible[0]]
    for k in range(1, len(visible)):
        prev, ch = visible[k - 1], visible[k]
        if gaps[k - 1] >= word_gap:
            out.append(Char(" ", prev.x1, prev.y0, ch.x0, prev.y1, prev.x1, prev.oy, prev.size, prev.font,
                            prev.bold and ch.bold, False, False))
        out.append(ch)
    return out, word_gap


def build_lines(raw_lines: list[list[Char]], pno: int, graphics: Graphics, mono: set[str]) -> list[Line]:
    lines: list[Line] = []
    for chars in raw_lines:
        chars, word_gap = _collapse_tracking(chars)
        for ch in chars:
            if ch.font in mono:
                ch.mono = True
        for run, uniform in ([] if chars[0].font == "OCR" else _uniform_runs(chars)):  # OCR: avanco uniforme
            if uniform:
                for ch in run:
                    ch.mono = True
        if graphics.code_bg:
            _mark_code_backgrounds(chars, graphics.code_bg)
        soft_end = chars[-1].c == "\u00ad"
        chars = [ch for ch in chars if ch.c != "\u00ad"]
        for part in _split_at_gaps(chars):
            part = _insert_missing_spaces(part, word_gap)
            while part and part[0].c == " ":
                part.pop(0)
            while part and part[-1].c == " ":
                part.pop()
            if part:
                lines.append(Line(part, pno, soft_hyphen_end=soft_end))
    return lines


def _mark_code_backgrounds(chars: list[Char], rects: list[tuple[pymupdf.Rect, bool]]) -> None:
    """Texto sobre um fundo cinza justo, dentro de uma frase = codigo inline."""
    visible = [ch for ch in chars if not ch.c.isspace()]
    if not visible:
        return
    for r, rounded in rects:
        inside = [ch for ch in visible if r.x0 - 1 <= (ch.x0 + ch.x1) / 2 <= r.x1 + 1
                  and r.y0 - 1 <= (ch.y0 + ch.y1) / 2 <= r.y1 + 1]
        if not inside or r.height > 1.6 * max(ch.size for ch in inside):
            continue
        # Celula de tabela sombreada contem a linha inteira e tem cantos retos.
        if len(inside) == len(visible) and not rounded:
            continue
        # So um fundo justo ao texto (com pouca folga) indica codigo inline; celulas de tabela e
        # faixas coloridas sao bem mais largas que o texto que contem.
        if inside[0].x0 - r.x0 > 6 or r.x1 - inside[-1].x1 > 6:
            continue
        first = chars.index(inside[0])
        last = chars.index(inside[-1])
        for ch in chars[first:last + 1]:
            ch.mono = True


def assign_vector_bullets(lines: list[Line], bullets: list[pymupdf.Rect]) -> None:
    for r in bullets:
        cy = (r.y0 + r.y1) / 2
        best: Line | None = None
        best_gap = 1e9
        for ln in lines:
            if ln.bullet_x0 is not None:
                continue
            if not (ln.y0 - 1.5 <= cy <= ln.y1 + 1.5):
                continue
            gap = ln.x0 - r.x1
            if 0.5 <= gap <= 24 and gap < best_gap:
                best, best_gap = ln, gap
        if best is not None and r.height <= best.size:
            best.bullet_x0 = r.x0
