"""Processa uma pasta como caixa de entrada.

Cada arquivo conversivel ganha um .md ao lado; o original convertido vai para a Lixeira e os .md gerados
em conversoes anteriores tambem. Os .md do usuario (sem a marca do ALLtoMD na primeira linha) nunca sao
tocados.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
import os
import sys
import time
import traceback
from collections.abc import Iterator
from dataclasses import dataclass, field
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__
from .formats import UNSUPPORTED, converter_for
from .result import ConversionError

MARKER = "<!-- ALLtoMD"
log = logging.getLogger("alltomd")
# .md gerados ha menos tempo que isso nao sao "antigos": arquivos colocados na pasta em sequencia rapida
# (duas conversoes seguidas) nao apagam o resultado um do outro.
STALE_AFTER = 120.0

_SKIP_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}
# Programas, atalhos e temporarios ficam de fora sem aparecer em "Ignorados" (ex.: run.bat da versao 1).
_SKIP_SUFFIXES = {".md", ".exe", ".pyw", ".py", ".bat", ".cmd", ".sh", ".ps1", ".lnk", ".url", ".ini", ".tmp",
                  ".crdownload", ".part", ".partial", ".download", ".lock", ".bak"}


@dataclass
class FileResult:
    source: Path
    output: Path | None = None
    details: str = ""
    warnings: list[str] = field(default_factory=list)
    error: str = ""
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return not self.error


@dataclass
class Report:
    folder: Path
    results: list[FileResult] = field(default_factory=list)
    ignored: list[tuple[str, str]] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    trashed: list[str] = field(default_factory=list)  # originais convertidos que foram para a Lixeira
    busy: bool = False
    watching: bool = False  # modo bandeja: a pasta continua sendo vigiada
    seconds: float = 0.0

    @property
    def converted(self) -> list[FileResult]:
        return [r for r in self.results if r.ok]

    @property
    def failed(self) -> list[FileResult]:
        return [r for r in self.results if not r.ok]


def log_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Logs"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "ALLtoMD" / "ALLtoMD.log"


def setup_logging() -> None:
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    for name in ("pymupdf", "fitz"):
        logging.getLogger(name).setLevel(logging.ERROR)


@contextlib.contextmanager
def single_instance(folder: Path) -> Iterator[bool]:
    """Evita duas conversoes ao mesmo tempo na mesma pasta (ex.: duplo clique repetido)."""
    key = hashlib.sha1(str(folder.resolve()).lower().encode("utf-8")).hexdigest()[:16]
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, f"Local\\ALLtoMD-{key}")
        already = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
        try:
            yield not already
        finally:
            if handle:
                kernel32.CloseHandle(handle)
        return
    import fcntl
    import tempfile

    with open(Path(tempfile.gettempdir()) / f"alltomd-{key}.lock", "w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def _hidden(path: Path) -> bool:
    if path.name.startswith((".", "~$", "~")):
        return True
    if os.name == "nt":
        try:
            return bool(path.stat().st_file_attributes & 0x2)  # FILE_ATTRIBUTE_HIDDEN
        except (OSError, AttributeError):
            return False
    return False


def scan(folder: Path) -> tuple[list[Path], list[tuple[str, str]]]:
    """Arquivos conversiveis da raiz da pasta e os ignorados (com o motivo)."""
    sources: list[Path] = []
    ignored: list[tuple[str, str]] = []
    me = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file() or _hidden(path) or path.name.lower() in _SKIP_NAMES or path.resolve() == me:
            continue
        suffix = path.suffix.lower()
        if converter_for(path) is not None:
            sources.append(path)
        elif suffix in _SKIP_SUFFIXES:
            continue
        else:
            ignored.append((path.name, UNSUPPORTED.get(suffix, "formato não suportado")))
    return sources, ignored


def is_generated(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return fh.readline().startswith(MARKER)
    except OSError:
        return False


def output_names(sources: list[Path]) -> dict[Path, Path]:
    """`relatorio.pdf` -> `relatorio.md`; se dois arquivos tem o mesmo nome, inclui a extensao.

    Um .md do proprio usuario com o mesmo nome nunca e sobrescrito: o novo vira "nome (ALLtoMD).md".
    """
    by_stem: dict[str, list[Path]] = {}
    for src in sources:
        by_stem.setdefault(src.stem.lower(), []).append(src)
    out = {}
    for group in by_stem.values():
        for src in group:
            name = f"{src.stem}.md" if len(group) == 1 else f"{src.stem} ({src.suffix.lstrip('.').lower()}).md"
            target = src.with_name(name)
            if target.exists() and not is_generated(target):
                target = src.with_name(f"{Path(name).stem} (ALLtoMD).md")
            out[src] = target
    return out


def wait_for_copies(paths: list[Path], timeout: float = 20.0) -> None:
    """Arquivos recem-colocados na pasta podem ainda estar sendo copiados: espera o tamanho estabilizar."""
    def snapshot() -> dict[Path, tuple[int, float]]:
        out = {}
        for p in paths:
            try:
                st = p.stat()
            except OSError:
                continue
            if time.time() - st.st_mtime < 3:
                out[p] = (st.st_size, st.st_mtime)
        return out

    fresh = snapshot()
    deadline = time.monotonic() + timeout
    while fresh and time.monotonic() < deadline:
        time.sleep(0.6)
        now = snapshot()
        if all(now.get(p) == fresh[p] for p in fresh):
            return
        fresh = now


def _friendly(exc: BaseException) -> str:
    if isinstance(exc, ConversionError):
        return str(exc)
    if isinstance(exc, PermissionError):
        return ("Sem permissão para ler ou gravar o arquivo. Se ele estiver aberto em outro programa "
                "(Excel, Word, leitor de PDF), feche-o e rode de novo.")
    if isinstance(exc, MemoryError):
        return "O arquivo é grande demais para a memória disponível."
    if isinstance(exc, FileNotFoundError):
        return "O arquivo foi movido ou apagado durante a conversão."
    if isinstance(exc, ModuleNotFoundError):
        return (f"Falta a biblioteca '{exc.name}' neste Python. Rode o install.bat da pasta do projeto "
                "(ou py -m pip install -r requirements.txt) e tente de novo.")
    return f"Falha inesperada ao converter ({type(exc).__name__}). Os detalhes técnicos estão no log: {log_path()}"


def _write(path: Path, text: str) -> None:
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return
        except (OSError, UnicodeDecodeError):
            pass
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def convert_file(src: Path, out: Path) -> FileResult:
    result = FileResult(src)
    start = time.monotonic()
    try:
        conversion = converter_for(src)(src)  # type: ignore[misc]
        header = f"{MARKER} {__version__} · origem: {src.name}"
        if conversion.details:
            header += f" · {conversion.details}"
        _write(out, f"{header} -->\n{conversion.markdown}")
        result.output = out
        result.details = conversion.details
        result.warnings = conversion.warnings
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira mensagem para o usuario
        result.error = _friendly(exc)
        log.error("Falha em %s: %s\n%s", src, exc, traceback.format_exc())
    result.seconds = time.monotonic() - start
    return result


def to_trash(path: Path) -> bool:
    """Manda para a Lixeira. False se nao der (ex.: pasta de rede sem Lixeira)."""
    try:
        from send2trash import send2trash

        send2trash(str(path))
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Nao consegui mandar %s para a Lixeira: %s", path, exc)
        return False


def _discard(paths: list[Path]) -> list[str]:
    """Remove .md antigos gerados pelo ALLtoMD: Lixeira quando possivel, senao apaga (sao refeitos)."""
    removed = []
    for path in paths:
        try:
            if not to_trash(path):
                path.unlink(missing_ok=True)
            removed.append(path.name)
        except OSError as exc:
            log.warning("Nao consegui remover %s: %s", path, exc)
    return removed


def stale_outputs(folder: Path, keep: set[str]) -> list[Path]:
    """.md gerados pelo ALLtoMD em conversoes anteriores (fora `keep`, mais velhos que STALE_AFTER)."""
    now = time.time()
    out = []
    for p in folder.glob("*.md"):
        try:
            old = now - p.stat().st_mtime > STALE_AFTER
        except OSError:
            continue
        if old and p.name.lower() not in keep and is_generated(p):
            out.append(p)
    return out


def process_folder(folder: Path, sources: list[Path] | None = None, keep_originals: bool = False) -> Report:
    """Uma conversao na pasta (sem trava): converte, manda originais e .md antigos para a Lixeira."""
    report = Report(folder)
    start = time.monotonic()
    found, report.ignored = scan(folder)
    explicit = sources is None
    sources = found if sources is None else [s for s in sources if s in set(found)]
    wait_for_copies(sources)
    targets = output_names(sources)
    for src in sources:
        report.results.append(convert_file(src, targets[src]))
    produced = {r.output.name.lower() for r in report.results if r.output}
    if report.results or explicit:  # uma nova conversao (ou execucao pedida): limpa os .md anteriores
        report.removed = _discard(stale_outputs(folder, produced))
    if not keep_originals:
        for r in report.converted:
            if to_trash(r.source):
                report.trashed.append(r.source.name)
            else:
                r.warnings.append("O original não pôde ir para a Lixeira e continua na pasta.")
    report.seconds = time.monotonic() - start
    log.info("Pasta %s: %d convertidos, %d com erro, %d ignorados, %d .md antigos e %d originais na Lixeira "
             "(%.1fs)", folder, len(report.converted), len(report.failed), len(report.ignored),
             len(report.removed), len(report.trashed), report.seconds)
    return report


def run_folder(folder: Path, keep_originals: bool = False) -> Report:
    """Converte a pasta uma vez (duplo clique sem a bandeja), com trava contra execucoes simultaneas."""
    with single_instance(folder) as acquired:
        if not acquired:
            return Report(folder, busy=True)
        return process_folder(folder, keep_originals=keep_originals)


def run_files(files: list[Path]) -> Report:
    """Arquivos soltos (arrastados sobre o icone): o .md fica ao lado de cada um."""
    report = Report(files[0].parent if files else Path.cwd())
    start = time.monotonic()
    wait_for_copies(files)
    for src in files:
        if converter_for(src) is None:
            report.ignored.append((src.name, UNSUPPORTED.get(src.suffix.lower(), "formato não suportado")))
            continue
        report.results.append(convert_file(src, output_names([src])[src]))
    report.seconds = time.monotonic() - start
    return report


def merge_reports(reports: list[Report]) -> Report:
    if len(reports) == 1:
        return reports[0]
    merged = Report(reports[0].folder)
    for r in reports:
        merged.results += r.results
        merged.ignored += r.ignored
        merged.removed += r.removed
        merged.trashed += r.trashed
        merged.busy = merged.busy or r.busy
        merged.seconds += r.seconds
    return merged
