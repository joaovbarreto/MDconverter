from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass

from .model import Line, Row, Table

BULLET_GLYPHS = set("•●○◦▪■□▫◆◇►▶▸➢➤✓✔❖‣∙·*-–—o§")
_PAGE_NUMBER = re.compile(r"^((p[aá]g(ina)?\.?|page|folha|fl\.)?\s*#(\s*(de|of|/|-)\s*#)?|[ivxlc]{1,6})$")
TOC_ENTRY = re.compile(r"^(?P<title>.*?[^\s.·…_-])\s*(?:[.·…_]\s*){4,}\s*(?P<page>\d{1,4}|[ivxlcIVXLC]{1,6})$")


def toc_title(row: Row) -> str | None:
    text = " ".join(" ".join(s.text.strip() for s in f) for f in row.fields)
    if row.badge:
        text = f"{row.badge}. {text}"
    m = TOC_ENTRY.match(text.strip())
    return m.group("title").strip() if m else None


def _furniture_key(text: str) -> str:
    key = re.sub(r"\d+", "#", text.lower())
    return re.sub(r"\s+", " ", key).strip(" .-·|")


def find_furniture(pages: list[list[Line]], heights: list[float], body: float) -> list[set[int]]:
    """Cabecalhos e rodapes: linhas nas margens que se repetem nas paginas, numeros de pagina
    e letras miudas coladas na borda (cabecalho de impressao do navegador)."""
    n = len(pages)
    zone_lines: list[list[tuple[Line, str, str]]] = []
    counts: dict[tuple[str, str], int] = {}
    h_of: dict[int, float] = {}
    for lines, h in zip(pages, heights):
        for ln in lines:
            h_of[id(ln)] = h
        found = []
        seen: set[tuple[str, str]] = set()
        for ln in lines:
            band = "top" if ln.y1 <= 0.095 * h else "bottom" if ln.y0 >= 0.905 * h else ""
            if not band:
                continue
            key = _furniture_key(ln.text)
            found.append((ln, band, key))
            if (band, key) not in seen:
                seen.add((band, key))
                counts[(band, key)] = counts.get((band, key), 0) + 1
        zone_lines.append(found)
    threshold = max(2, math.ceil(0.5 * n))
    result: list[set[int]] = []
    for found in zone_lines:
        drop = set()
        for ln, band, key in found:
            if _PAGE_NUMBER.match(key) or (n >= 2 and counts[(band, key)] >= threshold):
                drop.add(id(ln))
            elif ln.size <= 0.8 * body and len(key) <= 120 and (ln.y1 <= 0.06 * h_of[id(ln)]
                                                               or ln.y0 >= 0.94 * h_of[id(ln)]):
                drop.add(id(ln))
        result.append(drop)
    return result


@dataclass
class _Item:
    ref: Line | Table
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def is_line(self) -> bool:
        return isinstance(self.ref, Line)


def _gaps(intervals: list[tuple[float, float]], min_gap: float) -> list[tuple[float, float]]:
    out = []
    ordered = sorted(intervals)
    if not ordered:
        return out
    end = ordered[0][1]
    for a, b in ordered[1:]:
        if a - end >= min_gap:
            out.append((end, a))
        end = max(end, b)
    return out


def _text_columns(left: list[_Item], right: list[_Item]) -> bool:
    def stats(side: list[_Item]) -> tuple[float, float] | None:
        lines = [i for i in side if i.is_line]
        if len(lines) < 3:
            return None
        words = statistics.median(len(i.ref.text.split()) for i in lines)
        width = statistics.median(i.x1 - i.x0 for i in lines)
        return words, width

    a, b = stats(left), stats(right)
    return bool(a and b and a[0] >= 4 and b[0] >= 4 and a[1] >= 90 and b[1] >= 90)


def _split_x(items: list[_Item], mid: float) -> tuple[list[_Item], list[_Item]]:
    left = [i for i in items if (i.x0 + i.x1) / 2 < mid]
    right = [i for i in items if (i.x0 + i.x1) / 2 >= mid]
    return left, right


def _sectioned(items: list[_Item], depth: int) -> list[_Item] | None:
    """Colunas de texto interrompidas por itens que ocupam a largura toda (titulos, tabelas)."""
    x0 = min(i.x0 for i in items)
    x1 = max(i.x1 for i in items)
    narrow = [i for i in items if i.x1 - i.x0 < 0.62 * (x1 - x0)]
    for g0, g1 in sorted(_gaps([(i.x0, i.x1) for i in narrow], 8), key=lambda g: g[0] - g[1]):
        mid = (g0 + g1) / 2
        spanning = sorted((i for i in items if i.x0 < mid < i.x1), key=lambda i: i.y0)
        if not spanning:
            continue
        rest = [i for i in items if not (i.x0 < mid < i.x1)]
        pieces: list[list[_Item] | _Item] = []
        start = -1e9
        for sp in spanning:
            sec = [i for i in rest if start <= (i.y0 + i.y1) / 2 < sp.y0 + 0.5]
            if sec:
                pieces.append(sec)
            pieces.append(sp)
            start = sp.y0 + 0.5
        tail = [i for i in rest if (i.y0 + i.y1) / 2 >= start]
        if tail:
            pieces.append(tail)
        if not any(isinstance(p, list) and _text_columns(*_split_x(p, mid)) for p in pieces):
            continue
        out: list[_Item] = []
        for p in pieces:
            if isinstance(p, _Item):
                out.append(p)
                continue
            left, right = _split_x(p, mid)
            if _text_columns(left, right):
                out += _cut(left, depth + 1) + _cut(right, depth + 1)
            else:
                out += _cut(p, depth + 1)
        return out
    return None


def _cut(items: list[_Item], depth: int = 0) -> list[_Item]:
    if len(items) <= 1 or depth > 200:
        return sorted(items, key=lambda i: (i.y0, i.x0))
    vgaps = _gaps([(i.x0, i.x1) for i in items], 8)
    for g0, g1 in sorted(vgaps, key=lambda g: g[0] - g[1]):
        left, right = _split_x(items, (g0 + g1) / 2)
        if _text_columns(left, right):
            return _cut(left, depth + 1) + _cut(right, depth + 1)
    sectioned = _sectioned(items, depth)
    if sectioned is not None:
        return sectioned
    hgaps = _gaps([(i.y0, i.y1) for i in items], 0.01)
    if hgaps:
        g0, g1 = max(hgaps, key=lambda g: g[1] - g[0])
        mid = (g0 + g1) / 2
        top = [i for i in items if i.y1 <= mid]
        bottom = [i for i in items if i.y1 > mid]
        if top and bottom:
            return _cut(top, depth + 1) + _cut(bottom, depth + 1)
    if vgaps:
        g0, g1 = max(vgaps, key=lambda g: g[1] - g[0])
        left, right = _split_x(items, (g0 + g1) / 2)
        if left and right:
            return _cut(left, depth + 1) + _cut(right, depth + 1)
    return sorted(items, key=lambda i: (round(i.y0), i.x0))


def reading_order(lines: list[Line], tables: list[Table]) -> list[Line | Table]:
    items = [_Item(ln, ln.x0, ln.y0, ln.x1, ln.y1) for ln in lines]
    items += [_Item(t, t.x0, t.y0, t.x1, t.y1) for t in tables]
    return [i.ref for i in _cut(items)]


def _same_visual_row(row_lines: list[Line], ln: Line) -> bool:
    last = row_lines[-1]
    y0 = min(s.y0 for s in row_lines)
    y1 = max(s.y1 for s in row_lines)
    overlap = min(y1, ln.y1) - max(y0, ln.y0)
    return overlap >= 0.4 * min(y1 - y0, ln.y1 - ln.y0) and ln.x0 >= last.x1 - 2


def _make_row(segs: list[Line], body_size: float) -> Row:
    marker = marker_x0 = badge = None
    first = segs[0].text.strip()
    if len(segs) > 1 and len(first) == 1 and first in BULLET_GLYPHS:
        marker, marker_x0 = "-", segs[0].x0
        segs = segs[1:]
    elif len(segs) > 1 and re.fullmatch(r"\d{1,3}[.)]?", first):
        rest = segs[1:]
        if max(s.size for s in rest) >= 1.12 * body_size or all(s.is_bold for s in rest):
            badge = first.rstrip(".)")
            segs = rest
    fields: list[list[Line]] = [[segs[0]]]
    for seg in segs[1:]:
        prev = fields[-1][-1]
        if seg.x0 - prev.x1 <= 1.5 * max(seg.size, prev.size):
            fields[-1].append(seg)
        else:
            fields.append([seg])
    row = Row(fields, segs[0].page, marker=marker, marker_x0=marker_x0, badge=badge)
    return row


def build_rows(ordered: list[Line | Table], body_size: float) -> list[Row | Table]:
    out: list[Row | Table] = []
    cur: list[Line] = []
    for item in ordered:
        if isinstance(item, Table):
            if cur:
                out.append(_make_row(cur, body_size))
                cur = []
            out.append(item)
            continue
        if cur and _same_visual_row(cur, item):
            cur.append(item)
        else:
            if cur:
                out.append(_make_row(cur, body_size))
            cur = [item]
    if cur:
        out.append(_make_row(cur, body_size))
    return out


_VALUE = re.compile(r"^[+\-−]?(?:R\$\s?|US\$\s?|USD\s?)?\d[\d.,]*\s?(?:%|k|mil|pts?|/\s?10)?$", re.IGNORECASE)


def _field_text(f: list[Line]) -> str:
    return " ".join(s.text.strip() for s in f)


def _is_key_value(r: Row | Table) -> bool:
    if not isinstance(r, Row) or not r.is_fields or len(r.fields) != 2:
        return False
    label, value = _field_text(r.fields[0]), _field_text(r.fields[1])
    return bool(_VALUE.match(value)) and len(re.findall(r"[^\W\d_]", label)) >= 3


def _label_line(cand: Row | Table, kv: Row) -> bool:
    """Linha solta que e a outra metade de um rotulo quebrado em duas linhas."""
    if not isinstance(cand, Row) or cand.is_fields or cand.is_mono or _is_key_value(cand):
        return False
    label = kv.fields[0]
    return abs(cand.x0 - label[0].x0) <= 3 and abs(cand.size - kv.size) < 0.6 \
        and cand.x1 < kv.fields[1][0].x0 - 10 and min(abs(kv.y0 - cand.y1), abs(cand.y0 - kv.y1)) <= 0.8 * kv.size


def split_side_labels(rows: list[Row | Table]) -> list[Row | Table]:
    """Rotulo de coluna lateral grudado num item ("VISIVEL | — Atualizar capa") vira rotulo + item."""
    out: list[Row | Table] = []
    for r in rows:
        if isinstance(r, Row) and r.is_fields and len(r.fields) == 2:
            label, body = _field_text(r.fields[0]), _field_text(r.fields[1])
            if len(label) <= 40 and label == label.upper() and re.search(r"[^\W\d_]{3}", label) \
                    and re.match(r"^[–—-] \S", body):
                out.append(Row([r.fields[0]], r.page))
                segs = r.fields[1]
                if len(segs) > 1 and segs[0].text.strip() in BULLET_GLYPHS:
                    out.append(Row([segs[1:]], r.page, marker="-", marker_x0=segs[0].x0))
                else:
                    out.append(Row([segs], r.page))
                continue
        out.append(r)
    return out


def key_value_lists(rows: list[Row | Table]) -> list[Row | Table]:
    """Graficos de barras e quadros "rotulo .... valor" (3+ seguidos) viram lista "- rotulo: valor".

    Rotulos quebrados em duas linhas sao unidos (o valor fica alinhado a uma delas).
    """
    out: list[Row | Table] = []
    for r in rows:
        if isinstance(r, Row) and not r.is_fields and _VALUE.match(r.text.strip()) and out:
            # valor centralizado ao lado de um rotulo de 1-2 linhas
            labels: list[Row] = []
            for cand in reversed(out[-2:]):
                if isinstance(cand, Row) and not cand.is_fields and not _is_key_value(cand) \
                        and not _VALUE.match(cand.text.strip()) and cand.x1 < r.x0 - 10 \
                        and (not labels or abs(cand.x0 - labels[0].x0) <= 3) \
                        and cand.y0 - 0.8 * r.size <= (r.y0 + r.y1) / 2 <= cand.y1 + 1.2 * r.size + (
                            labels[0].y1 - cand.y1 if labels else 0):
                    labels.insert(0, cand)
                else:
                    break
            if labels and re.search(r"[^\W\d_]{3}", " ".join(x.text for x in labels)):
                del out[-len(labels):]
                r = Row([[s for x in labels for s in x.segments], r.segments], r.page)
        if _is_key_value(r) and out and _label_line(out[-1], r):
            prev = out.pop()
            r = Row([prev.segments + r.fields[0], r.fields[1]], r.page)
        elif isinstance(r, Row) and out and _is_key_value(out[-1]) and _label_line(r, out[-1]):
            kv = out.pop()
            r = Row([kv.fields[0] + r.segments, kv.fields[1]], kv.page)
        out.append(r)
    i = 0
    while i < len(out):
        j = i
        while j < len(out) and _is_key_value(out[j]):
            j += 1
        if j - i >= 3:
            for r in out[i:j]:
                r.sep, r.marker, r.marker_x0 = ": ", "-", r.x0
        i = max(j, i + 1)
    return out


def aligned_field_tables(rows: list[Row | Table]) -> list[Row | Table]:
    """Sequencias de linhas com campos alinhados em colunas viram tabela Markdown."""
    out: list[Row | Table] = []
    i = 0
    while i < len(rows):
        run: list[Row] = []
        j = i
        while j < len(rows) and isinstance(rows[j], Row) and rows[j].is_fields and not rows[j].is_mono \
                and toc_title(rows[j]) is None:
            run.append(rows[j])
            j += 1
        table = _rows_to_table(run) if len(run) >= 3 else None
        if table is not None:
            out.append(table)
            i = j
        else:
            out.append(rows[i])
            i += 1
    return out


def _rows_to_table(run: list[Row]) -> Table | None:
    labels = sum(1 for r in run for f in r.fields if re.match(r"^[^:]{1,30}:\s", " ".join(s.text for s in f) + " "))
    total_fields = sum(len(r.fields) for r in run)
    if labels >= 0.4 * total_fields:
        return None
    starts = sorted(f[0].x0 for r in run for f in r.fields)
    clusters: list[list[float]] = []
    for x in starts:
        if clusters and x - clusters[-1][-1] <= 6:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    cols = [statistics.mean(c) for c in clusters]
    if len(cols) < 2 or len(cols) > 12:
        return None
    grid: list[list[str]] = []
    for r in run:
        cells = [""] * len(cols)
        for f in r.fields:
            idx = min(range(len(cols)), key=lambda k: abs(cols[k] - f[0].x0))
            if abs(cols[idx] - f[0].x0) > 6 or cells[idx]:
                return None
            cells[idx] = " ".join(s.text.strip() for s in f)
        grid.append(cells)
    return Table(grid, min(r.x0 for r in run), min(r.y0 for r in run), max(r.x1 for r in run),
                 max(r.y1 for r in run), run[0].page)
