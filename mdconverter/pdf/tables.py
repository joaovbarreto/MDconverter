from __future__ import annotations

import statistics
from dataclasses import dataclass, field

import pymupdf

from .model import Char, Line, Run, Table
from .render import render_runs


@dataclass
class _Row:
    y0: float
    y1: float
    cells: list[pymupdf.Rect | None] | None = None  # None = linha sintetizada (sem retangulos)


@dataclass
class _Cand:
    x0: float
    x1: float
    xs: list[float]
    rows: list[_Row] = field(default_factory=list)

    @property
    def y0(self) -> float:
        return self.rows[0].y0

    @property
    def y1(self) -> float:
        return self.rows[-1].y1

    @property
    def ncols(self) -> int:
        return len(self.xs) - 1

    def row_height(self) -> float:
        return statistics.median(r.y1 - r.y0 for r in self.rows)


def _cluster(values: list[float], tol: float) -> list[float]:
    out: list[list[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [statistics.mean(c) for c in out]


def table_candidates(page: pymupdf.Page, area: pymupdf.Rect | None, drawings: list[dict]) -> list[_Cand]:
    if area is None:
        return []
    try:
        found = page.find_tables(clip=area, paths=drawings)
    except Exception:  # noqa: BLE001 - deteccao de tabela nunca deve derrubar a pagina
        return []
    out = []
    for t in found.tables:
        rows = []
        edges = []
        for r in t.rows:
            cells = [pymupdf.Rect(c) if c else None for c in r.cells]
            rows.append(_Row(r.bbox[1], r.bbox[3], cells))
            for c in cells:
                if c is not None:
                    edges += [c.x0, c.x1]
        if not rows or not edges:
            continue
        out.append(_Cand(t.bbox[0], t.bbox[2], _cluster(edges, 2.5), rows))
    return sorted(out, key=lambda c: c.y0)


def _visual_rows(lines: list[Line]) -> list[list[Line]]:
    rows: list[list[Line]] = []
    for ln in sorted(lines, key=lambda ln: ln.y0):
        if rows:
            y0 = min(x.y0 for x in rows[-1])
            y1 = max(x.y1 for x in rows[-1])
            if min(y1, ln.y1) - max(y0, ln.y0) >= 0.4 * min(y1 - y0, ln.y1 - ln.y0):
                rows[-1].append(ln)
                continue
        rows.append([ln])
    return rows


def _row_fits_columns(row: list[Line], xs: list[float]) -> bool:
    used = set()
    for ln in row:
        col = next((k for k in range(len(xs) - 1) if xs[k] - 3 <= ln.x0 < xs[k + 1]), None)
        if col is None or ln.x1 > xs[col + 1] + 3 or col in used:
            return False
        used.add(col)
    return len(used) >= 2


def _free_lines(lines: list[Line], cand: _Cand, y0: float, y1: float) -> list[Line]:
    return [ln for ln in lines if ln.x0 >= cand.x0 - 3 and ln.x1 <= cand.x1 + 3
            and (ln.y0 + ln.y1) / 2 > y0 and (ln.y0 + ln.y1) / 2 < y1]


def _merge(cands: list[_Cand], lines: list[Line]) -> list[_Cand]:
    """Une fragmentos de uma mesma tabela (ex.: linhas zebradas detectadas separadamente)."""
    out: list[_Cand] = []
    for c in cands:
        if out:
            prev = out[-1]
            same_box = abs(prev.x0 - c.x0) <= 3 and abs(prev.x1 - c.x1) <= 3
            height = statistics.median([r.y1 - r.y0 for r in prev.rows + c.rows])
            gap = c.y0 - prev.y1
            if same_box and -1 <= gap <= 2.6 * height:
                ref = prev if prev.ncols >= c.ncols else c
                gap_rows = _visual_rows(_free_lines(lines, ref, prev.y1, c.y0))
                if all(_row_fits_columns(r, ref.xs) for r in gap_rows):
                    merged = _Cand(min(prev.x0, c.x0), max(prev.x1, c.x1), ref.xs, list(prev.rows))
                    merged.rows += [_Row(min(x.y0 for x in r) - 1, max(x.y1 for x in r) + 1) for r in gap_rows]
                    merged.rows += c.rows
                    out[-1] = merged
                    continue
        out.append(c)
    return out


def _rule_ys(cand: _Cand, hrules: list[tuple[float, float, float]]) -> list[float]:
    """Alturas das linhas horizontais que atravessam a tabela (divisorias de registro)."""
    groups: list[list[tuple[float, float, float]]] = []
    for rule in sorted(hrules, key=lambda r: r[2]):
        if groups and rule[2] - groups[-1][-1][2] <= 1.5:
            groups[-1].append(rule)
        else:
            groups.append([rule])
    width = cand.x1 - cand.x0
    out = []
    for g in groups:
        cover = sum(max(0.0, min(x1, cand.x1) - max(x0, cand.x0)) for x0, x1, _ in g)
        if width > 0 and cover >= 0.7 * width:
            out.append(statistics.mean(r[2] for r in g))
    return out


def _band_fits_columns(band: list[Line], xs: list[float]) -> bool:
    """Registro com celulas de varias linhas: cada linha cabe numa coluna, e ha 2+ colunas."""
    used = set()
    for ln in band:
        col = next((k for k in range(len(xs) - 1) if xs[k] - 3 <= ln.x0 < xs[k + 1]), None)
        if col is None or ln.x1 > xs[col + 1] + 3:
            return False
        used.add(col)
    return len(used) >= 2


def _extend(cand: _Cand, lines: list[Line], hrules: list[tuple[float, float, float]] | None = None) -> None:
    """Inclui linhas brancas vizinhas (sem retangulo) alinhadas as colunas da tabela."""
    if cand.ncols < 2:
        return
    height = cand.row_height()
    rules = _rule_ys(cand, hrules or [])
    # Divisorias horizontais abaixo da tabela delimitam registros com celulas de varias linhas.
    while rules:
        nxt = next((y for y in rules if y > cand.y1 + 2), None)
        if nxt is None or nxt - cand.y1 > 8 * height:
            break
        band = _free_lines(lines, cand, cand.y1 - 1, nxt + 1)
        if not band or not _band_fits_columns(band, cand.xs):
            break
        cand.rows.append(_Row(cand.y1, nxt))
    if rules and rules[-1] <= cand.y1 + 2:
        # ultimo registro (depois da ultima divisoria): linhas seguidas, com celulas de varias linhas
        band: list[Line] = []
        for row in _visual_rows(_free_lines(lines, cand, cand.y1 - 1, cand.y1 + 8 * height)):
            top = min(x.y0 for x in row)
            last = max(x.y1 for x in band) if band else cand.y1
            if top - last > 1.2 * height or not _band_fits_columns(band + row, cand.xs):
                break
            band += row
        if band and len(_visual_rows(band)) <= 4:
            cand.rows.append(_Row(cand.y1, max(x.y1 for x in band) + 1))
    for direction in (1, -1):
        while True:
            if direction == 1:
                near = _free_lines(lines, cand, cand.y1 - 1, cand.y1 + 1.6 * height)
            else:
                near = _free_lines(lines, cand, cand.y0 - 1.6 * height, cand.y0 + 1)
            rows = _visual_rows(near)
            if not rows:
                break
            row = rows[0] if direction == 1 else rows[-1]
            if not _row_fits_columns(row, cand.xs):
                break
            new = _Row(min(x.y0 for x in row) - 1, max(x.y1 for x in row) + 1)
            if direction == 1:
                cand.rows.append(new)
            else:
                cand.rows.insert(0, new)


def _cell_text(chars: list[Char], right: float) -> str:
    if not chars:
        return ""
    chars = sorted(chars, key=lambda ch: (round(ch.oy), ch.x0))
    lines: list[list[Char]] = [[chars[0]]]
    for ch in chars[1:]:
        if abs(ch.oy - lines[-1][-1].oy) > 0.5 * ch.size:
            lines.append([ch])
        else:
            lines[-1].append(ch)
    runs: list[Run] = []
    prev_last: Char | None = None
    for ln in lines:
        ln.sort(key=lambda ch: ch.x0)
        while ln and ln[0].c == " ":
            ln.pop(0)
        if not ln:
            continue
        if prev_last is not None:
            # Identificador longo quebrado pela largura da coluna: junta sem espaco.
            broken_word = prev_last.mono and ln[0].mono and prev_last.c not in " ,;" \
                and right - prev_last.x1 < 0.8 * prev_last.size
            if not broken_word:
                runs.append(Run(" "))
        for k, ch in enumerate(ln):
            if k and ch.c != " " and ln[k - 1].c != " " and ch.x0 - ln[k - 1].x1 > 0.22 * ch.size:
                runs.append(Run(" "))
            code = ch.mono and not ch.c.isspace()
            sup = ch.sup and ch.c.isdigit()
            if runs and runs[-1].code == code and runs[-1].sup == sup and runs[-1].link == ch.link \
                    and not runs[-1].text.isspace():
                runs[-1].text += ch.c
            else:
                runs.append(Run(ch.c, code, False, sup, ch.link))
        prev_last = ln[-1]
    return render_runs(runs, allow_bold=False)


def _split_wide_cell(rect: pymupdf.Rect, chars: list[Char], xs: list[float]) -> dict[int, list[Char]]:
    """Celula que cobre varias colunas: separa o texto nas bordas de coluna onde ha espaco vazio."""
    inner = [x for x in xs[1:-1] if rect.x0 + 2 < x < rect.x1 - 2]
    first = next((k for k in range(len(xs) - 1) if xs[k] - 3 <= rect.x0 < xs[k + 1]), 0)
    if not inner or not chars:
        return {first: chars}
    ink = sorted((ch for ch in chars if not ch.c.isspace()), key=lambda ch: ch.x0)
    cuts = []
    for x in inner:
        left = [ch for ch in ink if ch.x1 <= x + 0.5]
        right = [ch for ch in ink if ch.x0 >= x - 0.5]
        if left and right and len(left) + len(right) == len(ink):
            gap = min(ch.x0 for ch in right) - max(ch.x1 for ch in left)
            if gap >= 0.5 * ink[0].size:
                cuts.append(x)
    if not cuts:
        return {first: chars}
    out: dict[int, list[Char]] = {}
    bounds = [rect.x0] + cuts + [rect.x1]
    for k in range(len(bounds) - 1):
        col = next((c for c in range(len(xs) - 1) if xs[c] - 3 <= bounds[k] < xs[c + 1]), first)
        out[col] = [ch for ch in chars if bounds[k] - 0.5 <= (ch.x0 + ch.x1) / 2 < bounds[k + 1] + 0.5]
    return out


def _fill(cand: _Cand, lines: list[Line]) -> tuple[list[list[str]], set[int]]:
    xs = cand.xs
    ncols = len(xs) - 1
    inside = [ln for ln in lines if cand.x0 - 2 <= (ln.x0 + ln.x1) / 2 <= cand.x1 + 2
              and cand.y0 - 2 <= (ln.y0 + ln.y1) / 2 <= cand.y1 + 2]
    chars = [ch for ln in inside for ch in ln.chars]
    grid: list[list[str]] = []
    taken: set[int] = set()
    for row in cand.rows:
        cells = [""] * ncols
        in_row = [ch for ch in chars if row.y0 - 0.5 <= (ch.y0 + ch.y1) / 2 <= row.y1 + 0.5 and id(ch) not in taken]
        if row.cells is None or len(row.cells) != ncols:
            rects = [pymupdf.Rect(xs[k], row.y0, xs[k + 1], row.y1) for k in range(ncols)]
        else:
            rects = row.cells
        for rect in rects:
            if rect is None:
                continue
            cell_chars = [ch for ch in in_row if rect.x0 - 1 <= (ch.x0 + ch.x1) / 2 <= rect.x1 + 1
                          and id(ch) not in taken]
            taken.update(id(ch) for ch in cell_chars)
            for col, part in _split_wide_cell(rect, cell_chars, xs).items():
                text = _cell_text(part, rect.x1 - 2)
                if text:
                    cells[col] = (cells[col] + " " + text).strip()
        grid.append(cells)
    return grid, {id(ln) for ln in inside}


def _clean(grid: list[list[str]]) -> list[list[str]]:
    grid = [r for r in grid if any(c.strip() for c in r)]
    if not grid:
        return grid
    keep = [k for k in range(len(grid[0])) if any(r[k].strip() for r in grid)]
    grid = [[r[k] for k in keep] for r in grid]
    # Texto de uma celula que quebrou para uma "linha" nova so com aquela coluna preenchida.
    merged: list[list[str]] = []
    for row in grid:
        filled = [k for k, c in enumerate(row) if c]
        if merged and len(filled) == 1 and filled[0] > 0 and merged[-1][filled[0]]:
            merged[-1][filled[0]] += " " + row[filled[0]]
        else:
            merged.append(list(row))
    grid = merged
    # Colunas vizinhas que nunca tem conteudo ao mesmo tempo e uma delas sem cabecalho
    # (sobras de tabelas aninhadas ou de bordas internas): viram uma so.
    changed = True
    while changed and len(grid[0]) > 1:
        changed = False
        for k in range(len(grid[0]) - 1):
            if (not grid[0][k] or not grid[0][k + 1]) and all(not (r[k] and r[k + 1]) for r in grid):
                for r in grid:
                    r[k] = r[k] or r[k + 1]
                    del r[k + 1]
                changed = True
                break
    for r in grid:
        for k in range(len(r) - 1, 0, -1):
            if r[k] and r[k] == r[k - 1] and not grid[0][k]:
                r[k] = ""
    # Cabecalho em duas linhas ("Implantação" sobre "Teste | Produção"): vira uma linha so.
    if len(grid) >= 3 and not grid[1][0]:
        sub = [c for c in grid[1] if c]
        if len(sub) >= 2 and all(len(c) <= 30 and not any(ch.isdigit() for ch in c) for c in sub):
            grid[0] = [(h + " " + c).strip() for h, c in zip(grid[0], grid[1])]
            del grid[1]
    return grid


def build_tables(cands: list[_Cand], lines: list[Line], pno: int,
                 hrules: list[tuple[float, float, float]] | None = None) -> tuple[list[Table], set[int]]:
    tables: list[Table] = []
    used: set[int] = set()
    for cand in _merge(cands, lines):
        _extend(cand, lines, hrules)
        grid, consumed = _fill(cand, lines)
        grid = _clean(grid)
        if len(grid) < 2 or len(grid[0]) < 2:
            continue
        filled = sum(1 for r in grid for c in r if c)
        if filled < len(grid) * 1.5:
            continue
        # Grade muito esparsa = estrutura mal detectada (ex.: tabela sem linhas verticais);
        # o texto volta ao fluxo normal, onde colunas alinhadas viram tabela.
        if len(grid[0]) >= 4 and filled < 0.35 * len(grid) * len(grid[0]):
            continue
        # Caixas de texto corrido (formularios, quadros de destaque) nao sao tabela: celulas longas.
        cells = [c for r in grid for c in r if c]
        if len(grid[0]) <= 3 and cells and sum(map(len, cells)) / len(cells) > 250:
            continue
        code_chars = sum(c.count("`") for r in grid for c in r)
        if len(grid[0]) <= 2 and code_chars and code_chars >= filled:
            continue
        tables.append(Table(grid, cand.x0, cand.y0, cand.x1, cand.y1, pno))
        used |= consumed
    return tables, used


def _card_rows(boxes: list[pymupdf.Rect]) -> list[list[pymupdf.Rect]]:
    """Fileiras de 2+ caixas lado a lado, com o mesmo topo (cards de indicadores)."""
    uniq: list[pymupdf.Rect] = []
    for b in sorted(boxes, key=lambda r: (round(r.y0), r.x0)):
        if not any(abs(b.x0 - u.x0) < 2 and abs(b.y0 - u.y0) < 2 and abs(b.x1 - u.x1) < 2 for u in uniq):
            uniq.append(b)
    rows: list[list[pymupdf.Rect]] = []
    for b in uniq:
        row = next((r for r in rows if abs(r[0].y0 - b.y0) <= 3), None)
        if row is None:
            rows.append([b])
        else:
            row.append(b)
    out = []
    for row in rows:
        row.sort(key=lambda r: r.x0)
        if len(row) >= 2 and all(row[k + 1].x0 >= row[k].x1 - 1 for k in range(len(row) - 1)) \
                and max(r.height for r in row) <= 1.6 * min(r.height for r in row):
            out.append(row)
    return out


def build_cards(boxes: list[pymupdf.Rect], lines: list[Line], pno: int) -> tuple[list[Table], set[int]]:
    """Cards de indicador (numero grande + legenda pequena) viram itens "valor — legenda".

    Legendas logo abaixo do card (fonte, observacao) entram entre parenteses.
    """
    tables: list[Table] = []
    used: set[int] = set()
    for row in _card_rows(boxes):
        items: list[list[str]] = []
        taken: set[int] = set()
        bottom = max(r.y1 for r in row)
        for r in row:
            inside = sorted((ln for ln in lines if id(ln) not in used and r.x0 - 2 <= (ln.x0 + ln.x1) / 2 <= r.x1 + 2
                             and r.y0 - 2 <= (ln.y0 + ln.y1) / 2 <= r.y1 + 2), key=lambda ln: (ln.y0, ln.x0))
            if not inside:
                break
            big = max(ln.size for ln in inside)
            head = [ln for ln in inside if ln.size >= 0.9 * big]
            rest = [ln for ln in inside if ln.size < 0.9 * big]
            if not rest or big < 1.4 * statistics.median(ln.size for ln in rest) or len(head) > 2:
                break
            small = statistics.median(ln.size for ln in rest)
            captions: list[Line] = []
            edge = r.y1
            for ln in sorted(lines, key=lambda ln: ln.y0):
                if id(ln) in used or ln in inside or not r.x0 - 2 <= (ln.x0 + ln.x1) / 2 <= r.x1 + 2:
                    continue
                if edge - 1 <= ln.y0 <= edge + 2.2 * small and ln.size <= 1.25 * small and len(captions) < 3:
                    captions.append(ln)
                    edge = ln.y1
            value = " ".join(ln.text.strip() for ln in head)
            label = " ".join(ln.text.strip() for ln in rest)
            if captions:
                label += " (" + " ".join(ln.text.strip() for ln in captions) + ")"
            items.append([value, label])
            taken |= {id(ln) for ln in inside + captions}
            bottom = max(bottom, edge)
        else:
            used |= taken
            tables.append(Table(items, row[0].x0, row[0].y0, row[-1].x1, bottom, pno, kind="cards"))
    return tables, used
