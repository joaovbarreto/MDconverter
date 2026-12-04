from __future__ import annotations

import datetime as dt
import re
import warnings
import zipfile
from pathlib import Path

from ..mdtext import finalize, markdown_link, render_table
from ..result import Conversion, ConversionError

_BIG_FILE = 15 * 1024 * 1024  # acima disso: modo leve (sem celulas mescladas nem formulas)


def _decimals(fmt: str) -> int | None:
    m = re.search(r"0\.(0+)", fmt)
    return len(m.group(1)) if m else (0 if "0" in fmt else None)


def format_value(value: object, number_format: str = "General") -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "VERDADEIRO" if value else "FALSO"
    if isinstance(value, dt.datetime):
        if value.time() == dt.time(0, 0):
            return value.date().isoformat()
        return value.strftime("%Y-%m-%d %H:%M" if value.second == 0 else "%Y-%m-%d %H:%M:%S")
    if isinstance(value, (dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, dt.timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"
    if isinstance(value, (int, float)):
        fmt = number_format or "General"
        if "%" in fmt:
            places = _decimals(fmt.split("%")[0]) or 0
            return f"{value * 100:.{places}f}%"
        if isinstance(value, float):
            places = _decimals(fmt) if fmt != "General" else None
            if places is not None and places > 0:
                return f"{value:.{places}f}"
            if value.is_integer():
                return str(int(value))
            return format(value, ".15g")
        return str(value)
    return " ".join(str(value).split()) if "\n" not in str(value) else str(value).strip()


def _trim(rows: list[list[str]]) -> list[list[str]]:
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return rows
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    keep = [k for k in range(width) if any(r[k].strip() for r in rows)]
    return [[r[k] for k in keep] for r in rows]


def convert_xlsx(path: Path) -> Conversion:
    import openpyxl

    if not zipfile.is_zipfile(path):
        raise ConversionError(
            "Não é um .xlsx válido. Se for um .xls antigo, abra no Excel e use "
            "Salvar como > Pasta de Trabalho do Excel (.xlsx).")
    light = path.stat().st_size > _BIG_FILE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            wb = openpyxl.load_workbook(path, data_only=True, read_only=light)
            formulas = None if light else openpyxl.load_workbook(path, data_only=False)
        except Exception as exc:  # noqa: BLE001 - openpyxl levanta varios tipos
            raise ConversionError("A planilha está corrompida ou protegida por senha.") from exc
    try:
        parts: list[str] = []
        empty: list[str] = []
        for ws in wb.worksheets:
            fws = formulas[ws.title] if formulas is not None else None
            rows: list[list[str]] = []
            for r, row in enumerate(ws.iter_rows(), 1):
                cells = []
                for c, cell in enumerate(row, 1):
                    value = cell.value
                    if value is None and fws is not None:
                        raw = fws.cell(row=r, column=c).value
                        if isinstance(raw, str) and raw.startswith("="):
                            value = raw
                    text = format_value(value, getattr(cell, "number_format", "General"))
                    link = getattr(cell, "hyperlink", None)  # (o modo leve, de arquivos grandes, nao le links)
                    if text and link is not None and getattr(link, "target", None):
                        text = markdown_link(text, link.target)
                    cells.append(text)
                rows.append(cells)
            if not light and ws.merged_cells.ranges:
                for rng in ws.merged_cells.ranges:
                    top = rows[rng.min_row - 1][rng.min_col - 1] if rng.min_row <= len(rows) else ""
                    if not top or (rng.max_row - rng.min_row + 1) * (rng.max_col - rng.min_col + 1) > 20:
                        continue
                    for rr in range(rng.min_row - 1, min(rng.max_row, len(rows))):
                        for cc in range(rng.min_col - 1, rng.max_col):
                            while len(rows[rr]) <= cc:
                                rows[rr].append("")
                            rows[rr][cc] = top
            rows = _trim(rows)
            hidden = " (oculta)" if ws.sheet_state != "visible" else ""
            if not rows:
                empty.append(ws.title)
                continue
            parts.append(f"## {ws.title}{hidden}\n\n{render_table(rows)}")
    finally:
        wb.close()
        if formulas is not None:
            formulas.close()
    if not parts:
        raise ConversionError("A planilha não tem nenhuma célula preenchida.")
    if empty:
        parts.append("Abas vazias: " + ", ".join(empty) + ".")
    n = len(wb.sheetnames)
    md = f"# {path.stem}\n\n" + "\n\n".join(parts)
    return Conversion(finalize(md), f"{n} aba" + ("s" if n != 1 else ""))
