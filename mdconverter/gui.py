"""Janela de resultado: aparece so no fim, fecha com Enter ou Esc."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .app import Report, log
from .formats import supported_extensions
from .winmsg import native_message, set_window_icon

GREEN, ORANGE, RED, GRAY = "#1a7f37", "#b35900", "#c62828", "#57606a"


def _seconds(s: float) -> str:
    return f"{s:.1f} s" if s < 10 else f"{round(s)} s" if s < 90 else f"{s / 60:.1f} min"


def summary(report: Report) -> tuple[str, str]:
    """(titulo, cor) do resultado."""
    ok, bad = len(report.converted), len(report.failed)
    if report.busy:
        return "Já existe uma conversão em andamento nesta pasta", ORANGE
    if ok == 0 and bad == 0:
        return "Nenhum arquivo para converter", GRAY
    if bad == 0:
        return (f"✔ {ok} arquivo convertido" if ok == 1 else f"✔ {ok} arquivos convertidos"), GREEN
    if ok == 0:
        return (f"✖ O arquivo não pôde ser convertido" if bad == 1 else f"✖ Nenhum dos {bad} arquivos foi convertido"), RED
    return f"⚠ {ok} convertido{'s' if ok != 1 else ''}, {bad} com erro", ORANGE


def lines(report: Report) -> list[tuple[str, str]]:
    """Linhas (texto, estilo) do detalhe."""
    out: list[tuple[str, str]] = []
    if report.busy:
        return [("Aguarde a conversão atual terminar; a janela dela vai aparecer no fim.", "")]
    for r in report.results:
        if r.ok:
            extra = ", ".join(x for x in (r.details, _seconds(r.seconds)) if x)
            out.append((f"✔ {r.source.name} → {r.output.name if r.output else ''}  ({extra})", "ok"))
            out += [(f"    ⚠ {w}", "warn") for w in r.warnings]
        else:
            out.append((f"✖ {r.source.name}", "err"))
            out.append((f"    {r.error}", "errdetail"))
    if not report.results:
        exts = " ".join(e.lstrip(".") for e in supported_extensions())
        if report.watching:
            out.append(("Coloque nesta pasta os arquivos que quer converter: o ALLtoMD converte sozinho "
                        "enquanto estiver na bandeja (perto do relógio).", ""))
        else:
            out.append(("Coloque nesta pasta os arquivos que quer converter e execute de novo.", ""))
        out.append((f"Formatos aceitos: {exts}", "muted"))
    if report.ignored:
        out.append(("", ""))
        out.append(("Ignorados:", "muted"))
        out += [(f"    {name} — {reason}", "muted") for name, reason in report.ignored]
    if report.trashed or report.removed:
        out.append(("", ""))
    if report.trashed:
        names = ", ".join(report.trashed[:5]) + ("…" if len(report.trashed) > 5 else "")
        out.append((f"Originais convertidos enviados para a Lixeira: {names}", "muted"))
    if report.removed:
        names = ", ".join(report.removed[:5]) + ("…" if len(report.removed) > 5 else "")
        out.append((f".md de conversões anteriores enviados para a Lixeira: {names}", "muted"))
    return out


def text_report(report: Report) -> str:
    title, _ = summary(report)
    body = "\n".join(t for t, _ in lines(report))
    return f"ALLtoMD — {title}\nPasta: {report.folder}\n\n{body}\n"


def _open_folder(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        pass


def _prepare_windows() -> None:
    if os.name != "nt":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def _bring_to_front(root) -> None:  # noqa: ANN001 - tk.Tk
    root.lift()
    root.attributes("-topmost", True)
    root.focus_force()
    if os.name == "nt":
        try:
            import ctypes

            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except (AttributeError, OSError):
            pass


def show(report: Report, master=None) -> None:  # noqa: ANN001 - raiz do tkinter da bandeja
    """Janela de resultado. Com `master` (modo bandeja) abre por cima e espera fechar, sem novo Tk."""
    try:
        _prepare_windows()
        import tkinter as tk
        from tkinter import font as tkfont

        root = tk.Toplevel(master) if master is not None else tk.Tk()
        set_window_icon(root)
    except Exception:  # noqa: BLE001 - sem Tk: caixa nativa do Windows ou resumo no terminal
        log.exception("Janela de resultado indisponivel")
        if not native_message(text_report(report), bool(report.failed)) and sys.stdout:
            sys.stdout.write(text_report(report))
        return

    title, color = summary(report)
    root.title("ALLtoMD")
    root.configure(bg="white")
    root.resizable(True, True)
    base = tkfont.nametofont("TkDefaultFont")
    family = "Segoe UI" if os.name == "nt" else base.actual("family")
    head_font = (family, 13, "bold")
    body_font = (family, 10)
    small_font = (family, 9)

    frame = tk.Frame(root, bg="white", padx=18, pady=14)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text=title, font=head_font, fg=color, bg="white", anchor="w", justify="left",
             wraplength=620).pack(fill="x")
    tk.Label(frame, text=f"Pasta: {report.folder}", font=small_font, fg=GRAY, bg="white", anchor="w",
             justify="left", wraplength=620).pack(fill="x", pady=(2, 8))

    detail = lines(report)
    visual = sum(max(1, -(-len(t) // 84)) for t, _ in detail)  # linhas na tela, contando as quebras
    height = min(max(visual, 3), 18)
    box = tk.Frame(frame, bg="white")
    box.pack(fill="both", expand=True)
    text = tk.Text(box, height=height, width=86, wrap="word", font=body_font, relief="flat", bg="#f6f8fa",
                   padx=10, pady=8, borderwidth=0, highlightthickness=0)
    scroll = tk.Scrollbar(box, command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    text.pack(side="left", fill="both", expand=True)
    if visual > height:
        scroll.pack(side="right", fill="y")
    text.tag_configure("ok", foreground="#1f2328")
    text.tag_configure("warn", foreground=ORANGE)
    text.tag_configure("err", foreground=RED, font=(family, 10, "bold"))
    text.tag_configure("errdetail", foreground="#1f2328")
    text.tag_configure("muted", foreground=GRAY)
    for line, tag in detail:
        text.insert("end", line + "\n", tag)
    text.configure(state="disabled")

    buttons = tk.Frame(frame, bg="white")
    buttons.pack(fill="x", pady=(12, 0))

    def close(_event=None) -> None:  # noqa: ANN001
        root.destroy()

    ok = tk.Button(buttons, text="OK", width=12, command=close, default="active")
    ok.pack(side="right")
    tk.Button(buttons, text="Abrir pasta", width=12,
              command=lambda: (_open_folder(report.folder), close())).pack(side="right", padx=(0, 8))
    tk.Label(buttons, text="Enter ou Esc fecha", font=small_font, fg=GRAY, bg="white").pack(side="left")
    root.bind("<Return>", close)
    root.bind("<KP_Enter>", close)
    root.bind("<Escape>", close)
    root.protocol("WM_DELETE_WINDOW", close)

    root.update_idletasks()
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 3
    root.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    _bring_to_front(root)
    ok.focus_set()
    root.after(400, lambda: root.attributes("-topmost", False))
    auto_close = os.environ.get("ALLTOMD_FECHAR_JANELA")  # testes automaticos do .exe: fecha sozinha
    if auto_close:
        root.after(int(float(auto_close) * 1000), close)
    log.info("Janela de resultado aberta: %s", title)
    if master is not None:
        root.wait_window()
    else:
        root.mainloop()
