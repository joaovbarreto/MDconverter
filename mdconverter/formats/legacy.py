"""Formatos antigos (.doc, .xls, .ppt) e OpenDocument (.odt, .ods, .odp).

- .xls e lido direto (xlrd), sem precisar de nada instalado.
- Os demais sao convertidos para o formato moderno (.docx, .xlsx, .pptx) pelo Office instalado no
  computador (Word, Excel ou PowerPoint, invisiveis, via PowerShell) ou, se nao houver Office, pelo
  LibreOffice. O arquivo moderno passa pelo conversor normal.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from ..mdtext import finalize, render_table
from ..result import Conversion, ConversionError
from .xlsx import format_value

# extensao -> (aplicativo do Office, formato de destino, codigo do formato no SaveAs)
_TARGETS = {
    ".doc": ("Word", ".docx", 16), ".dot": ("Word", ".docx", 16), ".odt": ("Word", ".docx", 16),
    ".wps": ("Word", ".docx", 16),
    ".xls": ("Excel", ".xlsx", 51), ".ods": ("Excel", ".xlsx", 51), ".xlsb": ("Excel", ".xlsx", 51),
    ".ppt": ("PowerPoint", ".pptx", 24), ".pps": ("PowerPoint", ".pptx", 24), ".pot": ("PowerPoint", ".pptx", 24),
    ".odp": ("PowerPoint", ".pptx", 24),
}
EXTENSIONS = tuple(_TARGETS)
TIMEOUT = 180

_SCRIPTS = {
    "Word": """$ErrorActionPreference='Stop'; $a=New-Object -ComObject Word.Application
try { $a.Visible=$false; $a.DisplayAlerts=0
  $d=$a.Documents.Open($env:A_SRC, $false, $true, $false, 'x', 'x')
  $dst=[string]$env:A_DST; $fmt=[int]$env:A_FMT
  try { $d.SaveAs2($dst, $fmt) } catch { $d.SaveAs([ref]$dst, [ref]$fmt) }
  $d.Close($false) } finally { $a.Quit() }""",
    "Excel": """$ErrorActionPreference='Stop'; $a=New-Object -ComObject Excel.Application
try { $a.Visible=$false; $a.DisplayAlerts=$false
  $b=$a.Workbooks.Open($env:A_SRC, 0, $true, 5, 'x', 'x')
  $b.SaveAs($env:A_DST, [int]$env:A_FMT); $b.Close($false) } finally { $a.Quit() }""",
    "PowerPoint": """$ErrorActionPreference='Stop'; $a=New-Object -ComObject PowerPoint.Application
try { $p=$a.Presentations.Open($env:A_SRC, -1, 0, 0)
  $p.SaveAs($env:A_DST, [int]$env:A_FMT); $p.Close() } finally { $a.Quit() }""",
}

_HELP = {
    "Word": "abra no Word (ou LibreOffice) e use Salvar como > .docx",
    "Excel": "abra no Excel (ou LibreOffice) e use Salvar como > .xlsx",
    "PowerPoint": "abra no PowerPoint (ou LibreOffice) e use Salvar como > .pptx",
}


def _soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        candidate = Path(base) / "LibreOffice" / "program" / "soffice.exe"
        if base and candidate.exists():
            return str(candidate)
    return None


def _via_office(app: str, src: Path, dst: Path, fmt: int) -> str | None:
    """Converte com o Office (so Windows). Devolve None se deu certo, ou o motivo da falha."""
    if os.name != "nt":
        return "Office indisponível"
    env = dict(os.environ, A_SRC=str(src), A_DST=str(dst), A_FMT=str(fmt))
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _SCRIPTS[app]],
            env=env, capture_output=True, text=True, errors="replace", timeout=TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if proc.returncode == 0 and dst.exists():
        return None
    lines = (proc.stderr or proc.stdout or "").strip().splitlines()
    return lines[-1][:300] if lines else "falha sem mensagem"


def _via_libreoffice(src: Path, outdir: Path, target_ext: str) -> Path | None:
    soffice = _soffice()
    if soffice is None:
        return None
    profile = Path(tempfile.mkdtemp(prefix="alltomd-lo-"))  # perfil proprio: nao briga com um LibreOffice aberto
    try:
        subprocess.run([soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
                        "--convert-to", target_ext.lstrip("."), "--outdir", str(outdir), str(src)],
                       capture_output=True, timeout=TIMEOUT,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    out = outdir / (src.stem + target_ext)
    return out if out.exists() else None


def modernize(path: Path, outdir: Path) -> tuple[Path, str]:
    """Converte para o formato moderno. Devolve (arquivo novo, programa usado)."""
    app, target_ext, fmt = _TARGETS[path.suffix.lower()]
    # Copia com nome simples: o Office se perde com alguns caracteres e caminhos de rede.
    src = outdir / f"origem{path.suffix.lower()}"
    shutil.copyfile(path, src)
    dst = outdir / f"origem{target_ext}"
    reason = _via_office(app, src, dst, fmt)
    if reason is None:
        return dst, app
    converted = _via_libreoffice(src, outdir, target_ext)
    if converted is not None:
        return converted, "LibreOffice"
    office_missing = re.search(r"80040154|COM type|tipo COM|class|Office indispon", reason or "", re.IGNORECASE)
    if os.name == "nt" and reason and not office_missing:
        raise ConversionError(f"O {app} não conseguiu abrir o arquivo (protegido por senha ou corrompido?). "
                              f"Detalhe: {reason}")
    raise ConversionError(f"Formato antigo ({path.suffix.lower()}): é preciso ter o {app} ou o LibreOffice "
                          f"instalado neste computador. Ou {_HELP[app]}.")


def _convert_xls_direct(path: Path) -> Conversion:
    import xlrd

    try:
        book = xlrd.open_workbook(str(path), formatting_info=True)
    except Exception:  # noqa: BLE001 - alguns .xls nao trazem formatacao legivel: tenta sem
        try:
            book = xlrd.open_workbook(str(path), formatting_info=False)
        except Exception as exc:  # noqa: BLE001 - xlrd levanta varios tipos
            raise ConversionError("A planilha .xls está corrompida ou protegida por senha.") from exc

    def number_format(cell) -> str:  # noqa: ANN001 - celula do xlrd
        try:
            xf = book.xf_list[cell.xf_index]
            return book.format_map[xf.format_key].format_str
        except (AttributeError, IndexError, KeyError, TypeError):
            return "General"

    parts: list[str] = []
    empty: list[str] = []
    for sheet in book.sheets():
        rows = []
        for r in range(sheet.nrows):
            cells = []
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                value = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        value = xlrd.xldate_as_datetime(value, book.datemode)
                    except Exception:  # noqa: BLE001
                        pass
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    value = bool(value)
                elif cell.ctype in (xlrd.XL_CELL_ERROR, xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    value = None
                cells.append(format_value(value, number_format(cell)))
            rows.append(cells)
        for r0, r1, c0, c1 in getattr(sheet, "merged_cells", []) or []:  # celula mesclada: repete o valor
            if r0 < len(rows) and c0 < len(rows[r0]) and rows[r0][c0] and (r1 - r0) * (c1 - c0) <= 20:
                for rr in range(r0, min(r1, len(rows))):
                    for cc in range(c0, min(c1, len(rows[rr]))):
                        rows[rr][cc] = rows[r0][c0]
        rows = [r for r in rows if any(x.strip() for x in r)]
        if not rows:
            empty.append(sheet.name)
            continue
        hidden = " (oculta)" if getattr(sheet, "visibility", 0) else ""
        parts.append(f"## {sheet.name}{hidden}\n\n{render_table(rows)}")
    if not parts:
        raise ConversionError("A planilha está vazia.")
    md = f"# {path.stem}\n\n" + "\n\n".join(parts)
    if empty:
        md += "\n\nAbas vazias: " + ", ".join(empty) + "."
    n = len(parts)
    return Conversion(finalize(md), f"{n} aba" + ("s" if n != 1 else ""))


def convert_legacy(path: Path) -> Conversion:
    if path.suffix.lower() == ".xls":
        try:
            return _convert_xls_direct(path)
        except ConversionError:
            pass  # .xls "estranho" (ex.: HTML salvo como .xls): tenta pelo Excel/LibreOffice
    from . import converter_for

    with tempfile.TemporaryDirectory(prefix="alltomd-") as tmp:
        modern, app = modernize(path, Path(tmp))
        result = converter_for(modern)(modern)  # type: ignore[misc]
    md = result.markdown
    if md.startswith("# origem\n"):
        md = f"# {path.stem}\n" + md[len("# origem\n"):]
    details = ", ".join(x for x in (result.details, f"convertido pelo {app}") if x)
    return replace(result, markdown=md, details=details)

