"""Ponto de entrada do ALLtoMD.

    ALLtoMD.exe                    converte a pasta do programa e fica na bandeja vigiando a pasta
    ALLtoMD.exe --bandeja [pasta]  inicia direto na bandeja (usado pelo "Iniciar com o Windows")
    ALLtoMD.exe --uma-vez          converte a pasta uma vez, mostra o resultado e fecha
    ALLtoMD.exe arq1.pdf pasta2    converte os arquivos/pastas indicados (arrastar no icone, "Enviar para")
    python -m mdconverter [caminhos] [--sem-janela] [--relatorio arquivo.txt] [--manter-originais]
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

from . import __version__


def app_folder() -> Path:
    """Pasta do .exe (ou do script) -- e ela que o duplo clique converte."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def main(argv: list[str] | None = None, default_folder: Path | None = None) -> int:
    from .app import Report, log, merge_reports, run_files, run_folder, setup_logging

    parser = argparse.ArgumentParser(prog="ALLtoMD", description="Converte documentos em Markdown para LLMs.")
    parser.add_argument("caminhos", nargs="*", help="arquivos ou pastas (padrão: a pasta do programa)")
    parser.add_argument("--sem-janela", action="store_true", help="não mostra a janela; escreve o resumo")
    parser.add_argument("--relatorio", type=Path, help="grava o resumo neste arquivo")
    parser.add_argument("--uma-vez", action="store_true", help="converte a pasta uma vez e fecha (sem bandeja)")
    parser.add_argument("--bandeja", action="store_true", help="inicia na bandeja sem mostrar janela")
    parser.add_argument("--manter-originais", action="store_true",
                        help="não manda os originais convertidos para a Lixeira")
    parser.add_argument("--version", action="version", version=f"ALLtoMD {__version__}")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:  # saida redirecionada no Windows usa cp1252: "✔" nao pode derrubar o resumo
                stream.reconfigure(errors="replace")
            except (ValueError, OSError):
                pass
    setup_logging()

    try:
        from .tray import load_config, trash_originals

        keep = args.manter_originais or not trash_originals(load_config())
        paths = [Path(p).expanduser().resolve() for p in args.caminhos]
        folder_mode = not paths or (args.bandeja and len(paths) == 1 and paths[0].is_dir())
        if not paths:
            paths = [default_folder or app_folder()]
        if folder_mode and not (args.sem_janela or args.uma_vez):
            code = _tray(paths[0], args.bandeja)
            if code is not None:
                return code
        reports: list[Report] = []
        files = [p for p in paths if p.is_file()]
        for folder in (p for p in paths if p.is_dir()):
            reports.append(run_folder(folder, keep_originals=keep))
        if files:
            reports.append(run_files(files))
        missing = [p for p in paths if not p.exists()]
        if not reports:
            reports.append(Report(paths[0].parent))
        report = merge_reports(reports)
        report.ignored += [(p.name, "não encontrado") for p in missing]
    except Exception as exc:  # noqa: BLE001 - nunca terminar sem avisar o usuario
        log.error("Erro fatal: %s\n%s", exc, traceback.format_exc())
        _fatal(f"O ALLtoMD encontrou um erro inesperado:\n\n{exc}", args.sem_janela)
        return 3

    from .gui import show, text_report

    if args.relatorio:
        args.relatorio.write_text(text_report(report), encoding="utf-8")
    if args.sem_janela:
        if sys.stdout:
            sys.stdout.write(text_report(report))
    else:
        show(report)
    if report.busy:
        return 4
    if report.failed:
        return 1
    return 0 if report.converted else 2


def _tray(folder: Path, silent: bool) -> int | None:
    """Modo bandeja; None se nao houver bandeja neste sistema (ai converte uma vez, como antes)."""
    from .app import log

    try:
        import pystray  # noqa: F401
    except Exception:  # noqa: BLE001 - Linux sem tela, pystray ausente: segue no modo de uma vez
        log.info("Bandeja indisponivel; convertendo uma vez")
        return None
    from .tray import run_tray

    try:
        return run_tray(folder, silent=silent)
    except Exception:  # noqa: BLE001 - bandeja falhou ao abrir: converte uma vez, como antes
        log.exception("Bandeja falhou; convertendo uma vez")
        return None


def _fatal(message: str, quiet: bool) -> None:
    if quiet:
        if sys.stderr:
            sys.stderr.write(message + "\n")
        return
    try:
        import tkinter as tk
        from tkinter import messagebox

        from .winmsg import set_window_icon

        root = tk.Tk()
        set_window_icon(root)
        root.withdraw()
        messagebox.showerror("ALLtoMD", message)
        root.destroy()
    except Exception:  # noqa: BLE001 - sem Tk: caixa nativa do Windows ou terminal
        from .winmsg import native_message

        if not native_message(message, error=True) and sys.stderr:
            sys.stderr.write(message + "\n")


if __name__ == "__main__":
    sys.exit(main())
