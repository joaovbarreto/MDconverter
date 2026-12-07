from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

from .layout import toc_title
from .model import Block, Line, Row, Run, Table
from .render import is_sql

_ORDERED = re.compile(r"^(\d{1,3}|[a-zA-Z]|[ivxlcIVXLC]{1,5})([.)])\s+(?=\S)")
_NUMBERED_SECTION = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)\.?\s*(?=[A-ZÀ-Ý])")
_END_SENTENCE = re.compile(r"[.!?:;]['\")\]]?$")
_STRICT_BULLETS = set("•●○◦▪■□▫◆◇►▶▸➢➤✓✔❖‣∙")
HYPHEN_JOIN = "\ue000"  # resolvido no final com o vocabulario do proprio documento


def _size_key(size: float) -> float:
    return round(size * 2) / 2


@dataclass
class DocStats:
    body_size: float
    pitches: dict[float, float] = field(default_factory=dict)
    heading_levels: dict[float, int] = field(default_factory=dict)
    numbered_base: int = 2
    has_title: bool = False
    cover_sizes: set[float] = field(default_factory=set)

    def pitch(self, size: float) -> float:
        return self.pitches.get(_size_key(size), 1.25 * size)

    def heading_level(self, row: Row) -> int:
        text = row.text.strip()
        if row.is_mono or not text or len(text) > 160 or row.is_fields:
            return 0
        if _size_key(row.size) in self.cover_sizes:
            return 0
        lvl = self.heading_levels.get(_size_key(row.size), 0)
        if lvl:
            return lvl
        if row.badge and (row.is_bold or row.size >= 1.05 * self.body_size):
            return min(4, max(self.heading_levels.values()) + 1) if self.heading_levels else 2
        m = _NUMBERED_SECTION.match(text)
        letters = [c for c in text if c.isalpha()]
        styled = row.is_bold or row.italic_ratio >= 0.8 or all(c.isupper() for c in letters)
        if m and len(text) <= 90 and not text.endswith((".", ";", ",")) and letters and styled \
                and abs(row.size - self.body_size) <= 1.5:
            return min(4, self.numbered_base + m.group(1).count("."))
        return 0


def body_size_of(pages: list[list[Line]]) -> float:
    counts: dict[float, int] = {}
    for lines in pages:
        for ln in lines:
            for ch in ln.chars:
                if not ch.mono and not ch.c.isspace():
                    k = _size_key(ch.size)
                    counts[k] = counts.get(k, 0) + 1
    if not counts:
        for lines in pages:
            for ln in lines:
                k = _size_key(ln.size)
                counts[k] = counts.get(k, 0) + len(ln.text)
    return max(counts.items(), key=lambda kv: kv[1])[0] if counts else 11.0


def doc_stats(pages_rows: list[list[Row | Table]], body: float) -> DocStats:
    stats = DocStats(body)
    samples: dict[float, list[float]] = {}
    heading_sizes: dict[float, list[Row]] = {}
    for rows in pages_rows:
        prev: Row | None = None
        for r in rows:
            if not isinstance(r, Row):
                prev = None
                continue
            text = r.text.strip()
            if not r.is_mono and r.size >= 1.12 * body and 0 < len(text) <= 160 and len(text.split()) <= 25 \
                    and not r.is_fields:
                heading_sizes.setdefault(_size_key(r.size), []).append(r)
            if prev is not None and abs(prev.size - r.size) <= 0.5 and abs(prev.x0 - r.x0) <= 40:
                p = r.baseline - prev.baseline
                if 0.9 * r.size <= p <= 2.4 * r.size:
                    samples.setdefault(_size_key(r.size), []).append(p)
            prev = r
    for k, values in samples.items():
        values.sort()
        stats.pitches[k] = values[len(values) // 4] if len(values) >= 4 else min(values)
    sizes = sorted(heading_sizes, reverse=True)
    if sizes:
        top = heading_sizes[sizes[0]]
        stats.has_title = len(top) == 1 and top[0].page == 0
        n_pages = len(pages_rows)
        level = 2
        for s in sizes:
            rows = heading_sizes[s]
            if stats.has_title and s == sizes[0]:
                stats.heading_levels[s] = 1
            elif n_pages >= 3 and all(r.page == 0 for r in rows):
                stats.cover_sizes.add(s)  # textos grandes so da capa: negrito, sem gastar nivel de titulo
            else:
                stats.heading_levels[s] = min(level, 4)
                level += 1
        stats.numbered_base = min(4, max(stats.heading_levels.values(), default=1) + 1)
    return stats


def normalize_numbered_headings(blocks: list[Block]) -> None:
    """Titulos numerados (1., 1.1., 1.1.1.) ganham nivel pela profundidade da numeracao."""
    numbered = []
    for b in blocks:
        if b.kind == "heading":
            m = re.match(r"^(\d{1,2}(?:\.\d{1,2})*)\.?\s", b.plain())
            if m:
                numbered.append((b, m.group(1).count(".")))
    roots = [b.level for b, depth in numbered if depth == 0]
    if not roots:
        return
    top = max(2, min(roots))
    for b, depth in numbered:
        b.level = min(4, top + depth)


def _footnote_start(row: Row, body: float) -> tuple[str, list[Run]] | None:
    """Definicao de nota de rodape: linha que comeca com um numero pequeno/sobrescrito."""
    if row.is_fields or row.is_mono or row.size > 1.1 * body:  # texto maior que o corpo: titulo numerado
        return None
    chars = [ch for ch in row.segments[0].chars]
    k = 0
    while k < len(chars) and chars[k].c.isdigit():
        k += 1
    if not 0 < k <= 3 or k >= len(chars):
        return None
    rest = [ch for ch in chars[k:] if not ch.c.isspace()]
    if not rest:
        return None
    num_size = max(ch.size for ch in chars[:k])
    rest_size = statistics.median(ch.size for ch in rest)
    if not (chars[0].sup or num_size <= 0.8 * rest_size):
        return None
    number = "".join(ch.c for ch in chars[:k])
    runs = _strip_marker(row.runs(), k)
    return number, runs


def _strip_marker(runs: list[Run], n: int) -> list[Run]:
    out = []
    for r in runs:
        if n <= 0:
            out.append(r)
            continue
        if len(r.text) <= n:
            n -= len(r.text)
            continue
        out.append(Run(r.text[n:], r.code, r.bold, r.sup, r.link))
        n = 0
    if out:
        out[0] = Run(out[0].text.lstrip(), out[0].code, out[0].bold, out[0].sup, out[0].link)
    return out


def _shared_link(before: list[Run], after: list[Run]) -> str | None:
    """Link que continua na linha seguinte: a juncao (espaco ou hifen) fica dentro dele."""
    if before and after and before[-1].link and before[-1].link == after[0].link:
        return before[-1].link
    return None


def _text_marker(row: Row) -> tuple[str, int, float] | None:
    """(marcador markdown, caracteres a remover, x do marcador) de um bullet escrito no texto."""
    first_line = row.segments[0]
    text = first_line.text
    if not text:
        return None
    c = text[0]
    rest = text[1:2]
    if c in _STRICT_BULLETS and (rest == " " or rest == ""):
        return "-", 1, first_line.x0
    if c in "-–—*" and rest == " " and len(text) > 2 and not text[2].isdigit():
        return "-", 1, first_line.x0
    if c in "o§" and rest == " " and len(first_line.chars) > 2:
        ch, nxt = first_line.chars[0], first_line.chars[2]
        if ch.font != nxt.font or first_line.chars[1].x1 - ch.x0 > 1.2 * ch.size:
            return "-", 1, first_line.x0
    m = _ORDERED.match(text)
    if m:
        token = m.group(1)
        if token.isalpha() and len(token) > 1 and not re.fullmatch(r"[ivxlc]+|[IVXLC]+", token):
            return None
        return m.group(1) + m.group(2), len(m.group(0)), first_line.x0
    return None


def _code_text(row: Row) -> tuple[float, str, float]:
    segs = row.segments
    cws = [segs[0].chars[k + 1].ox - segs[0].chars[k].ox for k in range(len(segs[0].chars) - 1)]
    cws = [w for w in cws if w > 0]
    cw = statistics.median(cws) if cws else 0.6 * row.size
    text = segs[0].text
    for prev, seg in zip(segs, segs[1:]):
        text += " " * max(1, round((seg.x0 - prev.x1) / cw)) + seg.text
    return segs[0].x0, text.rstrip(), cw


def finish_code(block: Block) -> None:
    entries = block.code_raw
    base = min(x for x, t, _ in entries if t.strip()) if any(t.strip() for _, t, _ in entries) else 0
    lines = []
    for x0, text, cw in entries:
        if text.startswith(" "):
            lines.append(text)
        else:
            lines.append(" " * max(0, round((x0 - base) / cw)) + text if cw else text)
    block.code_lines = lines


class Assembler:
    def __init__(self, stats: DocStats) -> None:
        self.stats = stats

    def page(self, items: list[Row | Table], page_right: dict[int, float]) -> list[Block]:
        blocks: list[Block] = []
        stack: list[float] = []
        for it in items:
            prev = blocks[-1] if blocks else None
            if isinstance(it, Table):
                blocks.append(Block("table", it.page, table=it, x0=it.x0, x1=it.x1, y0=it.y0, y1=it.y1))
                stack.clear()
                continue
            row = it
            if row.is_mono and not row.badge and prev is not None and prev.kind == "para" \
                    and not prev.plain().endswith(":") and self._continues_para(prev, row, page_right, slack=2.0):
                self._append(prev, row, row.runs())
                continue
            if self._sql_line(prev, row):
                if prev is not None and prev.kind == "sql" and self._close_pitch(prev, row):
                    prev.code_raw.append((row.x0, row.text, 0.0))
                    prev.last_baseline = row.baseline
                    prev.y1 = row.y1
                else:
                    b = Block("sql", row.page, x0=row.x0, y0=row.y0, y1=row.y1, last_baseline=row.baseline,
                              size=row.size)
                    b.code_raw = [(row.x0, row.text, 0.0)]
                    blocks.append(b)
                continue
            if row.is_mono and not row.badge:
                x0, text, cw = _code_text(row)
                if prev is not None and prev.kind == "code" and row.baseline - prev.last_baseline <= 3.2 * row.size \
                        and row.baseline > prev.last_baseline:
                    prev.code_raw.append((x0, text, cw))
                    prev.last_baseline = row.baseline
                    prev.y1 = row.y1
                    continue
                b = Block("code", row.page, x0=row.x0, y0=row.y0, y1=row.y1, last_baseline=row.baseline, size=row.size)
                b.code_raw = [(x0, text, cw)]
                blocks.append(b)
                continue
            title = toc_title(row)
            if title is not None:
                if title[:1].islower() and prev is not None and prev.kind in ("para", "fields"):
                    title = prev.plain().replace(" | ", " ") + " " + title
                    blocks.pop()
                    prev = blocks[-1] if blocks else None
                num = re.match(r"^(\d+(?:\.\d+)*)\.?(?=\s)", title)
                depth = num.group(1).count(".") if num else 0
                blocks.append(Block("item", row.page, runs=[Run(title)], level=depth, marker="-", x0=row.x0,
                                    text_x0=row.x0, y0=row.y0, y1=row.y1, last_baseline=row.baseline,
                                    size=row.size))
                blocks[-1].toc = True
                stack.clear()
                continue
            note = _footnote_start(row, self.stats.body_size)
            if note is not None:
                number, body_runs = note
                blocks.append(Block("footnote", row.page, runs=body_runs, marker=number, x0=row.x0,
                                    text_x0=row.x0, x1=row.x1, y0=row.y0, y1=row.y1, last_baseline=row.baseline,
                                    last_x1=row.x1, size=row.size))
                continue
            if prev is not None and prev.kind == "footnote" and not row.is_fields and self._close_pitch(prev, row) \
                    and abs(row.size - prev.size) <= 0.6:
                self._append(prev, row, row.runs())
                continue
            runs = row.runs()
            if row.badge:
                runs = [Run(f"{row.badge}. ")] + runs
            level = self.stats.heading_level(row)
            if level:
                text = row.text.strip()
                m = _NUMBERED_SECTION.match(text)
                if m and not row.badge and not text[m.end(1):m.end(1) + 2].startswith((". ", " ")):
                    runs = _strip_marker(runs, m.end() if text[m.end() - 1:m.end()] != " " else m.end())
                    runs = [Run(f"{m.group(1)}. ")] + runs
                if prev is not None and prev.kind == "heading" and prev.level == level \
                        and abs(prev.size - row.size) < 0.6 and 0 < row.baseline - prev.last_baseline <= 1.6 * row.size \
                        and not prev.plain().endswith((".", ":")):
                    prev.runs += [Run(" ")] + runs
                    prev.last_baseline = row.baseline
                    continue
                blocks.append(Block("heading", row.page, runs=runs, level=level, x0=row.x0, y0=row.y0,
                                    y1=row.y1, last_baseline=row.baseline, size=row.size))
                stack.clear()
                continue
            marker = None
            if row.marker or row.bullet_x0 is not None:
                mx = row.marker_x0 if row.marker_x0 is not None else row.bullet_x0
                marker = ("-", 0, mx)
            else:
                marker = _text_marker(row)
                # "— analista de..." numa linha que continua a frase anterior e travessao, nao marcador.
                text = row.segments[0].text
                if marker is not None and text[:1] in "-–—" and text[2:3].islower() and prev is not None \
                        and prev.kind in ("para", "item") and not _END_SENTENCE.search(prev.plain()) \
                        and abs(row.x0 - prev.text_x0) <= 3 and self._close_pitch(prev, row):
                    marker = None
            if marker is not None and not row.is_fields:
                md, strip, mx = marker
                tol = max(3.0, 0.45 * row.size)  # recuo de subnivel real e bem maior que meia letra
                while stack and mx < stack[-1] - tol:
                    stack.pop()
                if not stack or mx > stack[-1] + tol:
                    stack.append(mx)
                body_runs = _strip_marker(runs, strip) if strip else runs
                text_x0 = row.segments[0].chars[min(strip + 1, len(row.segments[0].chars) - 1)].x0 if strip \
                    else row.x0
                blocks.append(Block("item", row.page, runs=body_runs, level=len(stack) - 1, marker=md, x0=mx,
                                    text_x0=text_x0, y0=row.y0, y1=row.y1, last_baseline=row.baseline,
                                    last_x1=row.x1, size=row.size, x1=row.x1))
                continue
            if prev is not None and prev.kind == "item" and self._continues_item(prev, row):
                self._append(prev, row, runs)
                continue
            if prev is not None and prev.kind == "para" and self._continues_para(prev, row, page_right):
                self._append(prev, row, runs)
                continue
            # Paragrafo entre listas: a lista seguinte recomeca no primeiro nivel quando ele nao esta recuado
            # ou e um rotulo em maiusculas ("FRAQUEZAS (INTERNO)") que funciona como titulo da lista.
            label = row.text.strip()
            if stack and (row.x0 <= stack[0] + 3 or (len(label) <= 80 and label == label.upper()
                                                       and re.search(r"[^\W\d_]{3}", label))):
                stack.clear()
            kind = "fields" if row.is_fields else "para"
            if _size_key(row.size) in self.stats.cover_sizes:
                runs = [Run(r.text, r.code, True, r.sup, r.link) for r in runs]
            blocks.append(Block(kind, row.page, runs=runs, x0=row.x0, x1=row.x1, text_x0=row.x0, y0=row.y0,
                                y1=row.y1, last_baseline=row.baseline, last_x1=row.x1, size=row.size))
            blocks[-1].bold_line = row.is_bold
        for b in blocks:
            if b.kind != "heading":
                continue
            plain = b.plain()
            if len(plain) > 150:
                b.kind = "para"  # bloco de destaque em letra grande, nao titulo
            elif len(re.findall(r"[^\W\d_]", plain)) <= 2:
                # numero de destaque (indicador "7.6", "+1.000", "R$ 22k"): negrito, nao titulo
                b.kind = "para"
                b.runs = [Run(r.text, r.code, True, r.sup, r.link) for r in b.runs]
        return blocks

    def _sql_line(self, prev: Block | None, row: Row) -> bool:
        if row.is_fields:
            return False
        if is_sql(row.text):
            return True
        # Continuacao de um comando SQL que ainda nao terminou (ex.: "FROM ...", "WHERE ...").
        return prev is not None and prev.kind == "sql" and not prev.code_raw[-1][1].rstrip().endswith(";") \
            and self._close_pitch(prev, row) and row.x0 >= prev.x0 - 2

    def _append(self, block: Block, row: Row, runs: list[Run]) -> None:
        prev_text = block.plain()
        joiner = " "
        if block.soft_end:
            joiner = ""
        elif re.search(r"[A-Za-zÀ-ÿ]-$", prev_text) and row.text[:1].islower():
            joiner = HYPHEN_JOIN
        if joiner:
            block.runs.append(Run(joiner, link=_shared_link(block.runs, runs)))
        block.runs += runs
        block.last_baseline = row.baseline
        block.last_x1 = row.x1
        block.x1 = max(block.x1, row.x1)
        block.y1 = row.y1
        block.soft_end = row.soft_hyphen_end
        block.text_x0 = min(block.text_x0, row.x0) if block.kind == "para" else block.text_x0

    def _close_pitch(self, block: Block, row: Row) -> bool:
        pitch = row.baseline - block.last_baseline
        return 0 < pitch <= 1.3 * self.stats.pitch(row.size) + 0.6

    def _continues_item(self, item: Block, row: Row) -> bool:
        if row.is_fields or abs(row.size - item.size) > 0.6 or not self._close_pitch(item, row):
            return False
        if abs(row.x0 - item.text_x0) <= 6:
            return True
        return item.x0 - 2 <= row.x0 <= item.text_x0 + 6

    def _continues_para(self, para: Block, row: Row, page_right: dict[int, float], slack: float = 0.6) -> bool:
        if row.is_fields or abs(row.size - para.size) > slack or not self._close_pitch(para, row):
            return False
        if para.bold_line != row.is_bold and (row.is_bold or para.bold_line):
            return False
        prev_text = para.plain()
        if is_sql(row.text) and prev_text.endswith(";"):
            return False
        if not (para.text_x0 - 40 <= row.x0 <= para.text_x0 + 8):
            return False
        right = page_right.get(round(para.text_x0 / 10), para.x1)
        width = max(1.0, right - para.text_x0)
        if para.last_x1 < right - 0.15 * width and _END_SENTENCE.search(prev_text):
            return False
        return True


def column_rights(rows: list[Row | Table]) -> dict[int, float]:
    """Borda direita tipica do texto para cada inicio de coluna (chave = x0/10)."""
    out: dict[int, float] = {}
    for r in rows:
        if isinstance(r, Row) and not r.is_fields:
            for k in (round(r.x0 / 10) - 1, round(r.x0 / 10), round(r.x0 / 10) + 1):
                out[k] = max(out.get(k, 0), r.x1)
    return out


def _starts_lower(block: Block) -> bool:
    text = block.plain()
    return bool(text) and (text[0].islower() or text[0] in ",;)")


def merge_pages(pages: list[list[Block]], scanned: set[int] | None = None,
                ocr: set[int] | None = None) -> list[Block]:
    scanned = scanned or set()
    ocr = ocr or set()
    out: list[Block] = []
    for pno, blocks in enumerate(pages):
        blocks = list(blocks)
        if pno + 1 in scanned:
            out.append(Block("note", pno, marker=f"<!-- página {pno + 1}: imagem digitalizada, sem texto extraível -->"))
            out += blocks
            continue
        if pno + 1 in ocr:
            out.append(Block("note", pno, marker=f"<!-- página {pno + 1}: texto lido por OCR, confira nomes e números -->"))
            out += blocks
            continue
        if out and blocks:
            prev, first = out[-1], blocks[0]
            joined = False
            if prev.kind == first.kind and prev.kind in ("code", "sql"):
                prev.code_raw += first.code_raw
                joined = True
            elif prev.kind == "table" and first.kind == "table" and prev.table and first.table \
                    and prev.table.ncols == first.table.ncols:
                rows = first.table.rows
                if rows and [c.strip().lower() for c in rows[0]] == [c.strip().lower() for c in prev.table.rows[0]]:
                    rows = rows[1:]
                prev.table.rows += rows
                joined = True
            elif prev.kind in ("para", "item") and first.kind == "para" and _starts_lower(first) \
                    and not _END_SENTENCE.search(prev.plain()) and abs(prev.size - first.size) <= 0.6:
                hyphen = re.search(r"[A-Za-zÀ-ÿ]-$", prev.plain())
                prev.runs += [Run(HYPHEN_JOIN if hyphen else " ", link=_shared_link(prev.runs, first.runs))] + first.runs
                joined = True
            if joined:
                blocks = blocks[1:]
        if pno > 0 and blocks:
            out.append(Block("note", pno, marker=f"<!-- página {pno + 1} -->"))
        out += blocks
    for b in out:
        if b.kind == "code":
            finish_code(b)
        elif b.kind == "sql":
            b.code_lines = [t for _, t, _ in b.code_raw]
    return out
